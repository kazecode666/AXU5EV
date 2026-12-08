"""Nominal engineering estimates only. No controller or Studio access."""
from decimal import Decimal, ROUND_HALF_EVEN
from fractions import Fraction
import json

LSB = Fraction(10, 65536)
DSP_LSB = Fraction(3, 4096)


def quantize(value, fraction_length):
    scaled = value * 2**fraction_length
    code = int((Decimal(scaled.numerator) / scaled.denominator).to_integral_value(rounding=ROUND_HALF_EVEN))
    if not -(2**31) <= code < 2**31:
        raise ValueError("signed int32 overflow")
    return code, Fraction(code, 2**fraction_length) - value


def describe(value):
    return dict(exact=str(value), decimal=format(float(value), ".16g"))


def parameter(name, units, per_v, zero_v):
    gain = per_v * LSB
    bias = zero_v / LSB
    q24, gain_error = quantize(gain, 24)
    q16, bias_error = quantize(bias, 16)
    return dict(channel=name, units=units, nominal_gain=describe(gain), gain_q24=q24,
                gain_error=describe(gain_error), theoretical_zero_count=describe(bias),
                theoretical_bias_q16=q16, bias_error_count=describe(bias_error))


def main():
    phase_names = ("CH1 Ia", "CH2 Ib", "CH3 Ic")
    current_per_v = 1 / Fraction("0.044")
    channels = [parameter(name, "Apeak/count", current_per_v, Fraction("1.65")) for name in phase_names]
    channels += [parameter("CH4 Idc", "A/count", current_per_v, Fraction("1.65")),
                 parameter("CH5 Vdc", "V/count", Fraction(20), Fraction(0))]
    comparison = dict(dsp_adc_v_per_count=describe(DSP_LSB),
                      dsp_theoretical_a_per_count=describe(DSP_LSB*current_per_v),
                      f28335_model_0_01664_transferred=describe(Fraction("0.01664")*LSB/DSP_LSB),
                      older_pu_example_a_per_v=describe(Fraction("9.9")*2*Fraction("0.909")/3))
    print(json.dumps(dict(source="NOMINAL_NOT_MEASURED", adc_v_per_count=describe(LSB),
                          channels=channels, old_dsp_comparison=comparison), indent=2))


if __name__ == "__main__":
    main()
