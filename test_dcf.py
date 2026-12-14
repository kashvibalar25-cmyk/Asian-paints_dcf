import dcf

def test_matches_workbook():
    i = dcf.Inputs()
    assert abs(dcf.wacc_build(i)["wacc"] - 0.116277) < 1e-5
    assert abs(dcf.dcf_9y(i)["value"] - 789.16) < 0.01
    assert abs(dcf.dcf_20y(i)["value"] - 853.62) < 0.01
    assert abs(dcf.reverse_dcf_value(i, 0.15) - 2036) < 1

def test_implied_growth_hits_price():
    i = dcf.Inputs()
    g = dcf.implied_growth(i)
    assert abs(dcf.reverse_dcf_value(i, g) - i.price) < 0.5
