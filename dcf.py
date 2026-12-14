"""Asian Paints DCF logic. Pure functions, no Streamlit, so it can be tested.
All money in Rs crore unless stated. Mirrors the Excel workbook (v2)."""
from dataclasses import dataclass, field
from datetime import date

# FY27-FY29 come straight from the working model (not driven by growth input)
MODEL_SALES = [39309.272, 42825.544, 46470.3401048]
MODEL_MARGIN = [0.195, 0.198, 0.20]
MODEL_DA = [1336.515248, 1413.242952, 1487.050883]
MODEL_CAPEX = [2162.00996, 2141.2772, 2091.165304716]
MODEL_NWC = [606.17345430572, 561.96304162841, 582.503488117184]
# FY30-FY35 margins from the workbook (used by both DCFs)
MARGIN_30_35 = [0.201, 0.202, 0.203, 0.204, 0.204, 0.204]
GROWTH_30_35 = [0.08, 0.075, 0.07, 0.065, 0.06, 0.055]


@dataclass
class Inputs:
    price: float = 2564.3
    shares: float = 95.92            # crore
    fy26_sales: float = 35516.37
    debt: float = 3928.93
    cash: float = 7359.51
    tax: float = 0.268
    da_pct: float = 0.032
    capex_pct: float = 0.045
    nwc_pct: float = 0.18            # of change in sales
    terminal_g: float = 0.05
    steady_margin: float = 0.204
    fade_start_g: float = 0.08       # FY30 growth for 20Y fade
    # WACC build
    rf: float = 0.0734
    beta: float = 0.80
    erp: float = 0.055
    finance_cost: float = 195.41
    debt_prev: float = 2290.29
    # roll-forward
    price_date: date = date(2026, 12, 10)
    dividend: float = 23.0
    wacc_override: float | None = None


def wacc_build(i: Inputs):
    ke = i.rf + i.beta * i.erp
    kd = i.finance_cost / ((i.debt + i.debt_prev) / 2)
    mcap = i.price * i.shares
    wd = i.debt / (i.debt + mcap)
    wacc = ke * (1 - wd) + kd * (1 - i.tax) * wd
    return dict(cost_equity=ke, cost_debt=kd, debt_weight=wd, wacc=wacc, mcap=mcap)


def get_wacc(i: Inputs):
    return i.wacc_override if i.wacc_override is not None else wacc_build(i)["wacc"]


def roll_forward(value_mar26, i: Inputs, wacc=None):
    ke = i.rf + i.beta * i.erp
    yrs = (i.price_date - date(2026, 3, 31)).days / 365
    return value_mar26 * (1 + ke) ** yrs - i.dividend


def _fcff(sales, prev_sales, margin, da, capex, nwc, tax):
    ebit = sales * margin - da
    return ebit * (1 - tax) + da - capex - nwc


def dcf_9y(i: Inputs, wacc=None, g_override=None):
    wacc = get_wacc(i) if wacc is None else wacc
    g = i.terminal_g if g_override is None else g_override
    sales = list(MODEL_SALES); margins = list(MODEL_MARGIN)
    rows = []
    prev = i.fy26_sales
    for k in range(3):
        rows.append(dict(sales=sales[k], margin=margins[k],
                         fcff=_fcff(sales[k], prev, margins[k], MODEL_DA[k], MODEL_CAPEX[k], MODEL_NWC[k], i.tax)))
        prev = sales[k]
    for k in range(6):
        s = prev * (1 + GROWTH_30_35[k]); da = s * i.da_pct
        rows.append(dict(sales=s, margin=MARGIN_30_35[k],
                         fcff=_fcff(s, prev, MARGIN_30_35[k], da, s * i.capex_pct, (s - prev) * i.nwc_pct, i.tax)))
        prev = s
    pv = 0.0
    for t, r in enumerate(rows, 1):
        r["year"] = f"FY{26+t}E"; r["pv"] = r["fcff"] / (1 + wacc) ** t; pv += r["pv"]
    tv = rows[-1]["fcff"] * (1 + g) / (wacc - g) if wacc > g else 0.0
    pv_tv = tv / (1 + wacc) ** 9
    ev = pv + pv_tv
    eq = ev + i.cash - i.debt
    v = eq / i.shares
    return dict(rows=rows, ev=ev, equity=eq, value_mar26=v, value=roll_forward(v, i),
                tv_share=pv_tv / ev if ev else 0, wacc=wacc)


def dcf_20y(i: Inputs, wacc=None, g_override=None):
    wacc = get_wacc(i) if wacc is None else wacc
    g_end = i.terminal_g if g_override is None else g_override
    rows = []; prev = i.fy26_sales
    for t in range(1, 21):
        if t <= 3:
            s, m = MODEL_SALES[t-1], MODEL_MARGIN[t-1]
            da, cx, nw = MODEL_DA[t-1], MODEL_CAPEX[t-1], MODEL_NWC[t-1]
        else:
            gr = i.fade_start_g + (g_end - i.fade_start_g) * (t - 4) / 16
            s = prev * (1 + gr)
            m = MARGIN_30_35[t-4] if t <= 9 else i.steady_margin
            da, cx, nw = s * i.da_pct, s * i.capex_pct, (s - prev) * i.nwc_pct
        f = _fcff(s, prev, m, da, cx, nw, i.tax)
        rows.append(dict(year=f"FY{26+t}E", sales=s, margin=m, fcff=f, pv=f / (1 + wacc) ** t))
        prev = s
    pv = sum(r["pv"] for r in rows)
    tv = rows[-1]["fcff"] * (1 + g_end) / (wacc - g_end) if wacc > g_end else 0.0
    pv_tv = tv / (1 + wacc) ** 20
    ev = pv + pv_tv
    v = (ev + i.cash - i.debt) / i.shares
    return dict(rows=rows, ev=ev, value_mar26=v, value=roll_forward(v, i),
                tv_share=pv_tv / ev if ev else 0, wacc=wacc)


def reverse_dcf_value(i: Inputs, growth, wacc=None, margin=None):
    """Constant sales growth for 20 years, flat margin, then terminal growth."""
    wacc = get_wacc(i) if wacc is None else wacc
    margin = i.steady_margin if margin is None else margin
    prev = i.fy26_sales; pv = 0.0; f = 0.0
    for t in range(1, 21):
        s = prev * (1 + growth); da = s * i.da_pct
        f = _fcff(s, prev, margin, da, s * i.capex_pct, (s - prev) * i.nwc_pct, i.tax)
        pv += f / (1 + wacc) ** t; prev = s
    tv = f * (1 + i.terminal_g) / (wacc - i.terminal_g) if wacc > i.terminal_g else 0.0
    ev = pv + tv / (1 + wacc) ** 20
    return roll_forward((ev + i.cash - i.debt) / i.shares, i)


def implied_growth(i: Inputs, wacc=None, margin=None):
    """Bisection: growth rate whose DCF value equals the market price."""
    lo, hi = 0.0, 0.6
    if reverse_dcf_value(i, hi, wacc, margin) < i.price:
        return None
    for _ in range(80):
        mid = (lo + hi) / 2
        if reverse_dcf_value(i, mid, wacc, margin) < i.price: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def sensitivity(i: Inputs, fn=dcf_20y, waccs=None, gs=None):
    base = get_wacc(i)
    waccs = waccs or [base + d for d in (-0.02, -0.01, 0, 0.01, 0.02)]
    gs = gs or [0.04, 0.045, 0.05, 0.055, 0.06]
    return waccs, gs, [[fn(i, wacc=w, g_override=g)["value"] for g in gs] for w in waccs]
