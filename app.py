import streamlit as st
import pandas as pd
import dcf

st.set_page_config(page_title="Asian Paints DCF", layout="wide")
st.title("Asian Paints DCF explorer")
st.caption("Internal cross-check, not a price target. Rs crore unless stated. Defaults match the Excel workbook.")

d = dcf.Inputs()
with st.sidebar:
    st.header("Assumptions")
    st.subheader("Discount rate")
    rf = st.slider("Risk-free rate (%)", 5.0, 9.0, d.rf * 100, 0.05) / 100
    beta = st.slider("Equity beta", 0.2, 1.3, d.beta, 0.01)
    erp = st.slider("Equity risk premium (%)", 4.0, 8.0, d.erp * 100, 0.1) / 100
    st.subheader("Growth and margins")
    g_term = st.slider("Terminal growth (%)", 3.0, 7.0, d.terminal_g * 100, 0.1) / 100
    fade = st.slider("FY30 growth, start of 20Y fade (%)", 4.0, 14.0, d.fade_start_g * 100, 0.5) / 100
    margin = st.slider("Steady-state PBDIT margin (%)", 15.0, 26.0, d.steady_margin * 100, 0.1) / 100
    st.subheader("Cash needs")
    capex = st.slider("Capex / sales (%)", 2.0, 7.0, d.capex_pct * 100, 0.1) / 100
    nwc = st.slider("NWC / change in sales (%)", 5.0, 25.0, d.nwc_pct * 100, 0.5) / 100
    price = st.number_input("Current price (Rs)", value=d.price, step=10.0)

i = dcf.Inputs(rf=rf, beta=beta, erp=erp, terminal_g=g_term, fade_start_g=fade,
               steady_margin=margin, capex_pct=capex, nwc_pct=nwc, price=price)
w = dcf.wacc_build(i)
r9, r20 = dcf.dcf_9y(i), dcf.dcf_20y(i)

c = st.columns(4)
c[0].metric("WACC", f"{w['wacc']:.2%}", f"Ke {w['cost_equity']:.2%}", delta_color="off")
c[1].metric("9-year DCF / share", f"Rs {r9['value']:,.0f}")
c[2].metric("20-year DCF / share", f"Rs {r20['value']:,.0f}")
c[3].metric("Market price", f"Rs {price:,.0f}", f"{price / r20['value'] - 1:+.0%} vs 20Y DCF", delta_color="off")

t1, t2, t3, t4 = st.tabs(["20-year DCF", "9-year DCF", "Sensitivity", "Reverse DCF"])

def show(rows):
    df = pd.DataFrame(rows).set_index("year")[["sales", "margin", "fcff", "pv"]]
    df.columns = ["Sales", "PBDIT margin", "FCFF", "PV of FCFF"]
    st.dataframe(df.style.format({"Sales": "{:,.0f}", "PBDIT margin": "{:.1%}", "FCFF": "{:,.0f}", "PV of FCFF": "{:,.0f}"}), width="stretch")

with t1:
    st.write(f"Enterprise value Rs {r20['ev']:,.0f} cr. Terminal value is {r20['tv_share']:.0%} of it. "
             f"Value at 31-Mar-26 is Rs {r20['value_mar26']:,.0f}, rolled to the price date less the Rs 23 dividend.")
    st.line_chart(pd.DataFrame(r20["rows"]).set_index("year")["fcff"])
    show(r20["rows"])
with t2:
    st.write(f"Enterprise value Rs {r9['ev']:,.0f} cr. Terminal value is {r9['tv_share']:.0%} of it.")
    show(r9["rows"])
with t3:
    which = st.radio("Model", ["20-year", "9-year"], horizontal=True)
    ws, gs, grid = dcf.sensitivity(i, dcf.dcf_20y if which == "20-year" else dcf.dcf_9y)
    df = pd.DataFrame(grid, index=[f"WACC {x:.1%}" for x in ws], columns=[f"g {x:.1%}" for x in gs])
    st.caption("Value per share (Rs). Rows are WACC, columns are terminal growth.")
    st.dataframe(df.style.format("{:,.0f}").background_gradient(cmap="Blues", axis=None), width="stretch")
with t4:
    st.write("What constant sales growth for 20 years (flat margin, then terminal growth) would justify today's price?")
    gi = dcf.implied_growth(i)
    if gi is None:
        st.warning("Even 60% growth does not reach the price.")
    else:
        end = i.fy26_sales * (1 + gi) ** 20
        st.metric("Implied sales growth", f"{gi:.1%} a year",
                  f"sales x{(1 + gi) ** 20:.1f} to Rs {end / 1e5:,.1f} lakh cr", delta_color="off")
    gl = [0.08, 0.10, 0.12, 0.15, 0.18]
    st.dataframe(pd.DataFrame({"Growth": [f"{x:.0%}" for x in gl],
                               "Value / share (Rs)": [f"{dcf.reverse_dcf_value(i, x):,.0f}" for x in gl]}).set_index("Growth"))
