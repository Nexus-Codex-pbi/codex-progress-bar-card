# Certification preflight: high-contrast LED fit

## Baseline and intent

The existing LED fit keeps 24 high-contrast blocks inside a narrow track by
replacing the unlit blocks' 1 px borders with inset-only ink when the border
width makes the strip overflow. That repair stays in place. The wide certified
fixture has roughly 0.125 CSS px of final flex rounding, within the existing
scale-aware S5 tolerance, but the stricter 0.01 CSS px runtime decision
replaced the original outlines anyway.

## Change and verification

Apply S5's half-layout-pixel tolerance at the final measured width, scaled by
the rendered strip width as before. Keep the original DOM whenever the strip
is within tolerance; leave the inset-ring/baseline conversion and the S5 gate
unchanged for true overflow. There is no setting, capability or identity
change in this source commit and no golden/registry changes.

`python3 tests/hc_led_tolerance.py` runs the exact certified wide fixture against
certified source in standards and quirks modes. It compares the entire rendered
DOM and PNG, not only the LED area. It separately runs the real S5 geometry
gate on narrow high-contrast lists with fitting enabled and disabled, to show
the tolerance still repairs an existing multi-pixel overflow.

This is a browser regression check for a PRECERT Dev candidate, not proof of
Power BI Desktop parity, formatter coverage, or certification readiness.
