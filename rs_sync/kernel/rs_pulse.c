// SPDX-License-Identifier: GPL-2.0
/*
 * rs_pulse: CLOCK_REALTIME-scheduled GPIO pulse generator.
 *
 * Device-tree binding:
 *   compatible = "openai,rs-pulse";
 *   pulse-gpios = <&rp1_gpio 17 GPIO_ACTIVE_HIGH>;
 *
 * This is a best-effort Linux timer, not a hard-real-time waveform engine.
 * GPIO access from hrtimer context is permitted only for non-sleeping GPIOs.
 */
#include <linux/errno.h>
#include <linux/gpio/consumer.h>
#include <linux/hrtimer.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/spinlock.h>
#include <linux/sysfs.h>
#include <linux/slab.h>

#define RS_MIN_WIDTH_NS 1000ULL
#define RS_MAX_WIDTH_NS 60000000000ULL
#define RS_MIN_PERIOD_NS 1000000ULL
#define RS_MAX_PERIOD_NS 60000000000ULL
#define RS_MAX_COUNT 1000000U

struct rs_pulse {
    struct device *dev;
    struct gpio_desc *gpio;
    struct hrtimer timer;
    spinlock_t lock;
    u64 target_ns;
    u64 next_rise_ns;
    u64 width_ns;
    u64 period_ns;
    u32 count;             /* 0 means infinite */
    u32 pulses_done;
    bool armed;
    bool output_high;
};

static void rs_set_low(struct rs_pulse *p)
{
    gpiod_set_value(p->gpio, 0);
    p->output_high = false;
}

static enum hrtimer_restart rs_timer_fn(struct hrtimer *timer)
{
    struct rs_pulse *p = container_of(timer, struct rs_pulse, timer);
    unsigned long flags;
    u64 now;

    spin_lock_irqsave(&p->lock, flags);
    if (!p->armed) {
        spin_unlock_irqrestore(&p->lock, flags);
        return HRTIMER_NORESTART;
    }

    now = ktime_get_real_ns();
    if (p->output_high) {
        rs_set_low(p);
        if (p->count != 0 && p->pulses_done >= p->count) {
            p->armed = false;
            spin_unlock_irqrestore(&p->lock, flags);
            return HRTIMER_NORESTART;
        }

        /* Preserve the original phase. Skip elapsed slots, never rebase on now. */
        p->next_rise_ns += p->period_ns;
        if (p->next_rise_ns <= now) {
            u64 missed = (now - p->next_rise_ns) / p->period_ns + 1;
            p->next_rise_ns += missed * p->period_ns;
        }
        hrtimer_set_expires(timer, ns_to_ktime(p->next_rise_ns));
    } else {
        gpiod_set_value(p->gpio, 1);
        p->output_high = true;
        p->pulses_done++;
        hrtimer_set_expires(timer, ns_to_ktime(now + p->width_ns));
    }
    spin_unlock_irqrestore(&p->lock, flags);
    return HRTIMER_RESTART;
}

static ssize_t target_ns_show(struct device *dev, struct device_attribute *attr, char *buf)
{
    struct rs_pulse *p = dev_get_drvdata(dev);
    return sysfs_emit(buf, "%llu\n", p->target_ns);
}
static ssize_t target_ns_store(struct device *dev, struct device_attribute *attr,
                               const char *buf, size_t count)
{
    struct rs_pulse *p = dev_get_drvdata(dev);
    u64 v;
    if (kstrtou64(buf, 10, &v)) return -EINVAL;
    if (READ_ONCE(p->armed)) return -EBUSY;
    WRITE_ONCE(p->target_ns, v);
    return count;
}
static DEVICE_ATTR_RW(target_ns);

static ssize_t width_ns_show(struct device *dev, struct device_attribute *attr, char *buf)
{ struct rs_pulse *p = dev_get_drvdata(dev); return sysfs_emit(buf, "%llu\n", p->width_ns); }
static ssize_t width_ns_store(struct device *dev, struct device_attribute *attr,
                              const char *buf, size_t count)
{
    struct rs_pulse *p = dev_get_drvdata(dev); u64 v;
    if (kstrtou64(buf, 10, &v) || v < RS_MIN_WIDTH_NS || v > RS_MAX_WIDTH_NS) return -EINVAL;
    if (READ_ONCE(p->armed)) return -EBUSY;
    WRITE_ONCE(p->width_ns, v); return count;
}
static DEVICE_ATTR_RW(width_ns);

static ssize_t period_ns_show(struct device *dev, struct device_attribute *attr, char *buf)
{ struct rs_pulse *p = dev_get_drvdata(dev); return sysfs_emit(buf, "%llu\n", p->period_ns); }
static ssize_t period_ns_store(struct device *dev, struct device_attribute *attr,
                               const char *buf, size_t count)
{
    struct rs_pulse *p = dev_get_drvdata(dev); u64 v;
    if (kstrtou64(buf, 10, &v) || v < RS_MIN_PERIOD_NS || v > RS_MAX_PERIOD_NS) return -EINVAL;
    if (READ_ONCE(p->armed)) return -EBUSY;
    WRITE_ONCE(p->period_ns, v); return count;
}
static DEVICE_ATTR_RW(period_ns);

static ssize_t count_show(struct device *dev, struct device_attribute *attr, char *buf)
{ struct rs_pulse *p = dev_get_drvdata(dev); return sysfs_emit(buf, "%u\n", p->count); }
static ssize_t count_store(struct device *dev, struct device_attribute *attr,
                           const char *buf, size_t count)
{
    struct rs_pulse *p = dev_get_drvdata(dev); u32 v;
    if (kstrtou32(buf, 10, &v) || v > RS_MAX_COUNT) return -EINVAL;
    if (READ_ONCE(p->armed)) return -EBUSY;
    WRITE_ONCE(p->count, v); return count;
}
static DEVICE_ATTR_RW(count);

static ssize_t status_show(struct device *dev, struct device_attribute *attr, char *buf)
{
    struct rs_pulse *p = dev_get_drvdata(dev);
    unsigned long flags; ssize_t n;
    spin_lock_irqsave(&p->lock, flags);
    n = sysfs_emit(buf, "armed=%u output_high=%u pulses_done=%u count=%u target_ns=%llu next_rise_ns=%llu\n",
                   p->armed, p->output_high, p->pulses_done, p->count,
                   p->target_ns, p->next_rise_ns);
    spin_unlock_irqrestore(&p->lock, flags);
    return n;
}
static DEVICE_ATTR_RO(status);

static ssize_t arm_store(struct device *dev, struct device_attribute *attr,
                         const char *buf, size_t count)
{
    struct rs_pulse *p = dev_get_drvdata(dev);
    unsigned long flags; u32 v; u64 now;
    if (kstrtou32(buf, 10, &v) || v != 1) return -EINVAL;
    if (p->period_ns < p->width_ns) return -EINVAL;
    now = ktime_get_real_ns();
    if (p->target_ns <= now) return -ETIME;

    spin_lock_irqsave(&p->lock, flags);
    if (p->armed) { spin_unlock_irqrestore(&p->lock, flags); return -EBUSY; }
    rs_set_low(p);
    p->pulses_done = 0;
    p->next_rise_ns = p->target_ns;
    p->armed = true;
    hrtimer_start(&p->timer, ns_to_ktime(p->next_rise_ns), HRTIMER_MODE_ABS);
    spin_unlock_irqrestore(&p->lock, flags);
    return count;
}
static DEVICE_ATTR_WO(arm);

static ssize_t cancel_store(struct device *dev, struct device_attribute *attr,
                            const char *buf, size_t count)
{
    struct rs_pulse *p = dev_get_drvdata(dev); u32 v; unsigned long flags;
    if (kstrtou32(buf, 10, &v) || v != 1) return -EINVAL;
    hrtimer_cancel(&p->timer);
    spin_lock_irqsave(&p->lock, flags);
    p->armed = false;
    rs_set_low(p);
    spin_unlock_irqrestore(&p->lock, flags);
    return count;
}
static DEVICE_ATTR_WO(cancel);

static struct attribute *rs_attrs[] = {
    &dev_attr_target_ns.attr, &dev_attr_width_ns.attr, &dev_attr_period_ns.attr,
    &dev_attr_count.attr, &dev_attr_arm.attr, &dev_attr_cancel.attr,
    &dev_attr_status.attr, NULL,
};
static const struct attribute_group rs_attr_group = { .attrs = rs_attrs };

static int rs_pulse_probe(struct platform_device *pdev)
{
    struct rs_pulse *p;
    int ret;
    p = devm_kzalloc(&pdev->dev, sizeof(*p), GFP_KERNEL);
    if (!p) return -ENOMEM;
    p->dev = &pdev->dev;
    p->width_ns = 1000000ULL;
    p->period_ns = 1000000000ULL;
    p->count = 1;
    spin_lock_init(&p->lock);
    p->gpio = devm_gpiod_get(&pdev->dev, "pulse", GPIOD_OUT_LOW);
    if (IS_ERR(p->gpio)) return dev_err_probe(&pdev->dev, PTR_ERR(p->gpio), "failed to acquire pulse GPIO\n");
    if (gpiod_cansleep(p->gpio)) return dev_err_probe(&pdev->dev, -EINVAL, "GPIO can sleep; hrtimer output is unsafe\n");
    hrtimer_init(&p->timer, CLOCK_REALTIME, HRTIMER_MODE_ABS);
    p->timer.function = rs_timer_fn;
    platform_set_drvdata(pdev, p);
    ret = sysfs_create_group(&pdev->dev.kobj, &rs_attr_group);
    if (ret) return ret;
    dev_info(&pdev->dev, "ready; GPIO pulse output uses CLOCK_REALTIME; count=0 means infinite\n");
    return 0;
}

static int rs_pulse_remove(struct platform_device *pdev)
{
    struct rs_pulse *p = platform_get_drvdata(pdev);
    hrtimer_cancel(&p->timer);
    p->armed = false;
    rs_set_low(p);
    sysfs_remove_group(&pdev->dev.kobj, &rs_attr_group);
    return 0;
}

static const struct of_device_id rs_pulse_of_match[] = {
    { .compatible = "openai,rs-pulse" }, { }
};
MODULE_DEVICE_TABLE(of, rs_pulse_of_match);
static struct platform_driver rs_pulse_driver = {
    .probe = rs_pulse_probe,
    .remove = rs_pulse_remove,
    .driver = { .name = "rs_pulse", .of_match_table = rs_pulse_of_match },
};
module_platform_driver(rs_pulse_driver);
MODULE_LICENSE("GPL");
MODULE_AUTHOR("rs_sync project");
MODULE_DESCRIPTION("CLOCK_REALTIME-scheduled GPIO pulse train generator");
