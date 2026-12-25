# -*- coding: utf-8 -*-
"""
沪深京A股上市公司财务可视化平台（Streamlit + ECharts，仿新浪财经样式）
"""
import base64
import glob
import gzip
import json
import zipfile
from pathlib import Path

import streamlit as st

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"

# ==================== 自动解压 data_part*.zip / data.zip ====================
if not DATA.exists():
    part_zips = sorted(glob.glob(str(BASE / "data_part*.zip")))
    if part_zips:
        for zp in part_zips:
            with zipfile.ZipFile(zp) as z:
                z.extractall(BASE)
    elif (BASE / "data.zip").exists():
        with zipfile.ZipFile(BASE / "data.zip") as z:
            z.extractall(BASE)

st.set_page_config(page_title="沪深京A股 · 上市公司财务可视化", page_icon="📊", layout="wide")

if not DATA.exists():
    st.error("未找到 data 文件夹或 data.zip。请确认 data_part*.zip 已完整上传，或重新上传 data.zip。")
    st.stop()

# ==================== 内嵌 ECharts 5.5.1 ====================
_ECHARTS_B64 = (
    # 这里放你本地 main.py 里的完整 _ECHARTS_B64 字符串，不要截断
)

def _get_echarts_js():
    return gzip.decompress(base64.b64decode(_ECHARTS_B64)).decode("utf-8")

# ==================== 读取数据 ====================
@st.cache_data(ttl=3600)
def load_main_table():
    """读取 data/ 下的汇总表，优先找 A股.csv / 沪深300.csv"""
    candidates = [
        DATA / "A股.csv",
        DATA / "沪深300.csv",
        DATA / "沪深300数据" / "A股.csv",
        DATA / "沪深300数据" / "沪深300.csv",
    ]
    for p in candidates:
        if p.exists():
            try:
                df = pd.read_csv(p, encoding="utf-8-sig", dtype={"代码": str})
                df["代码"] = df["代码"].astype(str).str.zfill(6)
                if "名称" in df.columns:
                    df["名称"] = df["名称"].astype(str).str.replace(" ", "", regex=False)
                return df
            except Exception:
                continue
    return pd.DataFrame()

import pandas as pd

df_all = load_main_table()

if df_all.empty:
    st.error("data 目录中未找到汇总表（A股.csv / 沪深300.csv）。")
    st.stop()

# ==================== 查找个股目录 ====================
def find_stock_dir(code):
    patterns = [
        DATA / f"{code}_*",
        DATA / "沪深300数据" / f"{code}_*",
    ]
    for pattern in patterns:
        matches = sorted(glob.glob(str(pattern)))
        if matches:
            return Path(matches[0])
    return None

def read_stock_csv(code, filename):
    d = find_stock_dir(code)
    if not d:
        return None
    p = d / filename
    if not p.exists():
        return None
    try:
        return pd.read_csv(p, encoding="utf-8-sig")
    except Exception:
        return None

# ==================== 侧边栏 ====================
st.sidebar.title("🔍 A股公司搜索")
options = (df_all["代码"] + " " + df_all["名称"]).tolist()
default_idx = options.index("600519 贵州茅台") if "600519 贵州茅台" in options else 0
selected = st.sidebar.selectbox("选择公司", options, index=default_idx)
stock_code, stock_name = selected.split(" ", 1)

manual_code = st.sidebar.text_input("或输入6位代码", value="").strip()
if len(manual_code) == 6 and manual_code.isdigit():
    row = df_all[df_all["代码"] == manual_code]
    if len(row):
        stock_code = manual_code
        stock_name = row["名称"].values[0]

st.sidebar.success(f"✅ {stock_name}（{stock_code}）")
st.sidebar.caption(f"共 {len(df_all)} 只股票")

st.title(f"📊 {stock_name}（{stock_code}）财务可视化")

# ==================== 一、操盘必读 ====================
st.header("一、操盘必读")
col1, col2, col3 = st.columns(3)

with col1:
    st.subheader("① 主营收入构成")
    dim_files = {"按产品": "biz_按业务.csv", "按行业": "biz_按行业.csv", "按地区": "biz_按地区.csv"}
    available = {}
    for label, fn in dim_files.items():
        df = read_stock_csv(stock_code, fn)
        if df is not None and len(df) > 0:
            available[label] = df
    if not available:
        st.info("暂无主营构成数据")
    else:
        dim = st.radio("维度", list(available.keys()), horizontal=True, key="biz_dim")
        df = available[dim].copy()
        df["收入"] = pd.to_numeric(df["收入"], errors="coerce").fillna(0)
        df = df.groupby("业务", as_index=False)["收入"].sum()
        fig = go.Figure(go.Pie(labels=df["业务"], values=df["收入"], hole=0.45))
        fig.update_layout(height=340, margin=dict(t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

with col2:
    st.subheader("② 行业地位")
    metric = st.segmented_control(
        "对比指标", ["总市值", "市盈率", "营业收入", "归母净利润"],
        default="总市值", label_visibility="collapsed", key="ind_metric"
    )
    cur = df_all[df_all["代码"] == stock_code]
    if len(cur) == 0:
        st.warning("找不到该公司")
    else:
        industry = cur["行业"].values[0] if "行业" in cur.columns else "未知"
        peers = df_all[df_all["行业"] == industry].copy() if "行业" in df_all.columns else df_all.copy()
        if metric in peers.columns:
            peers["数值"] = pd.to_numeric(peers[metric], errors="coerce").fillna(0)
            peers = peers.sort_values("数值", ascending=False).reset_index(drop=True)
            peers["排名"] = peers.index + 1
            mean_val = peers["数值"].mean()
            median_val = peers["数值"].median()
            row_cur = peers[peers["代码"] == stock_code]
            cur_rank = int(row_cur["排名"].values[0]) if len(row_cur) else 1
            total = len(peers)
            st.markdown(f"**行业：{industry}　　排名：{cur_rank}/{total}**")
            top = peers.head(5).copy()
            if stock_code not in top["代码"].values:
                top = pd.concat([top, row_cur], ignore_index=True)
            rows = [
                {"排名": "", "名称": "行业中值", "数值": median_val, "color": "#2F6FED"},
                {"排名": "", "名称": "行业均值", "数值": mean_val, "color": "#E6A23C"},
            ]
            for _, r in top.iterrows():
                is_cur = r["代码"] == stock_code
                is_first = int(r["排名"]) == 1
                rows.append({
                    "排名": str(int(r["排名"])), "名称": r["名称"], "数值": float(r["数值"]),
                    "color": "#E8552D" if (is_cur or is_first) else "#2F6FED",
                })
            p_df = pd.DataFrame(rows)
            def fmt(v):
                if metric == "市盈率": return f"{v:.2f}"
                return f"{v/10000:.2f}万亿" if v >= 10000 else f"{v:.2f}亿"
            y_labels = [f"{r['排名']}　{r['名称']}" if r["排名"] else f"　　{r['名称']}" for _, r in p_df.iterrows()]
            fig = go.Figure(go.Bar(
                x=p_df["数值"], y=y_labels, orientation="h",
                marker_color=p_df["color"],
                text=[fmt(v) for v in p_df["数值"]],
                textposition="outside", cliponaxis=False,
            ))
            fig.update_layout(
                height=400, margin=dict(l=150, r=100, t=10, b=10),
                xaxis=dict(visible=False), yaxis=dict(autorange="reversed"),
                plot_bgcolor="white", bargap=0.45, showlegend=False,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("汇总表缺少对应指标列")

with col3:
    st.subheader("③ 估值分析")
    view_mode = st.segmented_control("视图", ["估值走势", "估值通道"], default="估值走势",
                                     label_visibility="collapsed", key="val_view")
    indicator = st.segmented_control("指标", ["市盈率", "市净率", "市销率", "市现率"], default="市盈率",
                                     label_visibility="collapsed", key="val_ind")
    year_range = st.selectbox("时间范围", [1, 3, 5], index=1, format_func=lambda x: f"{x}年",
                              label_visibility="collapsed", key="val_year")
    val_df = read_stock_csv(stock_code, f"valuation_{indicator}_{year_range}y.csv")
    if val_df is None or len(val_df) == 0:
        st.info("暂无估值数据")
    else:
        val_df["date"] = pd.to_datetime(val_df["date"])
        val_df = val_df.sort_values("date")
        cur_val = val_df["value"].iloc[-1]
        q30, q50, q70 = np.percentile(val_df["value"], [30, 50, 70])
        st.markdown(f"当前值(TTM)：**{cur_val:.2f}**　30分位 {q30:.2f}　50分位 {q50:.2f}　70分位 {q70:.2f}")
        fig = go.Figure(go.Scatter(
            x=val_df["date"], y=val_df["value"], mode="lines", name=indicator,
            line=dict(color="#1f77b4", width=1.6),
        ))
        if view_mode == "估值通道":
            fig.add_hrect(y0=q30, y1=q70, fillcolor="#dbeafe", opacity=0.35, line_width=0)
        fig.add_hline(y=q30, line_dash="dash", line_color="#2ecc71", line_width=1)
        fig.add_hline(y=q50, line_dash="dash", line_color="#888", line_width=1)
        fig.add_hline(y=q70, line_dash="dash", line_color="#e74c3c", line_width=1)
        fig.update_layout(
            height=360, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white",
            showlegend=False, hovermode="x unified",
            xaxis=dict(showgrid=False, rangeslider=dict(visible=True, thickness=0.12, bgcolor="#dbeafe")),
        )
        st.plotly_chart(fig, use_container_width=True)

# ==================== 二、财务分析 ====================
st.header("二、财务分析")

st.subheader("① 归母净利润年报（双Y轴）")
profit_df = read_stock_csv(stock_code, "profit.csv")
if profit_df is None or len(profit_df) == 0:
    st.info("暂无利润数据")
else:
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(x=profit_df["year"].astype(str), y=profit_df["revenue"],
                         name="营业收入（亿元）"), secondary_y=False)
    fig.add_trace(go.Scatter(x=profit_df["year"].astype(str), y=profit_df["profit"],
                             mode="lines+markers", name="归母净利润（亿元）"), secondary_y=True)
    fig.update_layout(height=400, hovermode="x unified", legend=dict(orientation="h", y=1.1))
    fig.update_yaxes(title_text="营业收入（亿元）", secondary_y=False)
    fig.update_yaxes(title_text="归母净利润（亿元）", secondary_y=True)
    st.plotly_chart(fig, use_container_width=True)

st.subheader("② 收支拆解（桑基图）")
sk_df = read_stock_csv(stock_code, "sankey.csv")
if sk_df is None or len(sk_df) == 0:
    st.info("暂无桑基图数据")
else:
    labels = sk_df["label"].dropna().tolist()
    link = sk_df.dropna(subset=["source", "target", "value"])
    fig = go.Figure(go.Sankey(
        node=dict(label=labels, pad=15, thickness=20),
        link=dict(source=link["source"].astype(int).tolist(),
                  target=link["target"].astype(int).tolist(),
                  value=link["value"].astype(float).tolist()),
    ))
    fig.update_layout(height=400, title_text="收支流向（单位：亿元）")
    st.plotly_chart(fig, use_container_width=True)

st.subheader("③ 五大财务能力雷达图")
radar_df = read_stock_csv(stock_code, "radar.csv")
if radar_df is None or len(radar_df) == 0:
    st.info("暂无雷达图数据")
else:
    cats = radar_df["category"].tolist()
    scores = radar_df["score"].astype(float).tolist()
    fig = go.Figure(go.Scatterpolar(
        r=scores + [scores[0]], theta=cats + [cats[0]],
        fill="toself", name=stock_name,
    ))
    fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100])), height=420)
    st.plotly_chart(fig, use_container_width=True)

st.subheader("④ 股价K线图（蜡烛图）")
kd = read_stock_csv(stock_code, "kline.csv")
if kd is None or len(kd) == 0:
    st.info("暂无K线数据")
else:
    kd["date"] = pd.to_datetime(kd["date"])
    fig = go.Figure(data=[go.Candlestick(
        x=kd["date"], open=kd["open"], high=kd["high"],
        low=kd["low"], close=kd["close"],
    )])
    fig.update_layout(height=450, xaxis_rangeslider_visible=False,
                      xaxis_rangebreaks=[dict(bounds=["sat", "mon"])])
    st.plotly_chart(fig, use_container_width=True)