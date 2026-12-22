"""PWM-to-RPM interpolation from REAL tachometer measurements; no inferred speed sensor."""
from __future__ import annotations


def calibration_pwm(target_rpm: float, low_pwm: int, low_rpm: float,
                    high_pwm: int, high_rpm: float) -> int:
    """Map target RPM to bounded PWM only when verified calibration is supplied."""
    if not (120 <= low_pwm < high_pwm <= 180):
        raise ValueError('Calibration PWM points must be increasing and between 120 and 180')
    if not (0 < low_rpm < high_rpm):
        raise ValueError('Calibration RPM measurements must be positive and increasing')
    if not (low_rpm <= target_rpm <= high_rpm):
        raise ValueError('Target RPM is outside measured calibration interval')
    return max(120,min(180,round(low_pwm+(float(target_rpm)-low_rpm)*(high_pwm-low_pwm)/(high_rpm-low_rpm))))


def speed_label(pwm: int) -> str:
    """PWM range category, NOT a measured RPM / mechanical speed."""
    if pwm <= 130: return 'LOW PWM setting (actual speed unmeasured)'
    if pwm >= 170: return 'HIGH PWM setting (actual speed unmeasured)'
    return 'MEDIUM PWM setting (actual speed unmeasured)'
