
import os
import pandas as pd
import psycopg
import streamlit as st
from databricks import sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

st.set_page_config(page_title="Malaysia fuel price tracker", page_icon="⛽", layout="wide")


def query(statement, params=None):
    cfg = Config()
    with sql.connect(server_hostname=cfg.host,
                     http_path=f"/sql/1.0/warehouses/{os.environ['WAREHOUSE_ID']}",
                     credentials_provider=lambda: cfg.authenticate) as conn:
        with conn.cursor() as cur:
            cur.execute(statement, params)
            return cur.fetchall_arrow().to_pandas()


@st.cache_data(ttl=3600, show_spinner="Loading prices…")
def load_prices():
    df = query("SELECT * FROM workspace.fuel.fuel_gold ORDER BY price_date")
    df["price_date"] = pd.to_datetime(df["price_date"])
    return df


def rm(value):
    return "Not recorded" if pd.isna(value) else f"RM {value:.2f}"


def explain(row):
    week = row["price_date"].date()
    notes = query("""SELECT * FROM workspace.fuel.price_notes
        WHERE note_date BETWEEN date_sub(:w, 7) AND :w""", {"w": week})
    if notes.empty:
        return "No sourced note covers this week, so the reason isn’t known.", notes
    reply = WorkspaceClient().serving_endpoints.query(
        name=os.environ["ENDPOINT"],
        messages=[
            ChatMessage(role=ChatMessageRole.SYSTEM, content=
                "Explain in under 100 words using only the data given.\n"
                f"Price: {row.to_dict()}\nNotes: {notes.to_dict('records')}"),
            ChatMessage(role=ChatMessageRole.USER, content="Why this RON95 price?")])
    return reply.choices[0].message.content, notes


def save_feedback(week, answer, helpful):
    token = WorkspaceClient().postgres.generate_database_credential(
        endpoint=os.environ["LAKEBASE_ENDPOINT"]).token
    # host, user, database and SSL mode come from the PG* variables
    with psycopg.connect(password=token) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS fuel_app")
        conn.execute("""CREATE TABLE IF NOT EXISTS fuel_app.feedback (
            created_at timestamptz DEFAULT now(), week date, answer text, helpful boolean)""")
        conn.execute("INSERT INTO fuel_app.feedback (week, answer, helpful) VALUES (%s, %s, %s)",
                     (week, answer, helpful))


prices = load_prices()
latest = prices.iloc[-1]

st.title("Malaysia fuel price tracker")
st.caption(f"RON95, week of {latest['price_date']:%d %B %Y}. "
           "Source: Ministry of Finance via data.gov.my (CC BY 4.0).")

a, b, c = st.columns(3)
change = latest["ron95_change"]
a.metric("Unsubsidised, per litre", rm(latest["ron95"]),
         None if pd.isna(change) else f"{change:+.2f} from last week",
         delta_color="inverse", border=True)
b.metric("BUDI95 price, per litre", rm(latest["ron95_budi95"]), border=True)
c.metric("Difference, per litre", rm(latest["ron95"] - latest["ron95_budi95"]), border=True)

trend, why = st.tabs(["Price trend", "Why did it change?"])

with trend:
    period = st.radio("Period", ["6 months", "1 year", "All"], index=1, horizontal=True)
    months = {"6 months": 6, "1 year": 12}.get(period)
    view = prices if months is None else prices[
        prices["price_date"] >= latest["price_date"] - pd.DateOffset(months=months)]
    chart = view.rename(columns={"ron95": "Unsubsidised", "ron95_budi95": "BUDI95"})
    st.line_chart(chart, x="price_date", y=["Unsubsidised", "BUDI95"],
                  color=["#C2410C", "#00695C"], x_label="Week", y_label="RM per litre")
    with st.expander("See the weekly figures"):
        st.dataframe(view.iloc[::-1], hide_index=True, use_container_width=True)

with why:
    week = st.selectbox("Week", prices["price_date"].iloc[::-1],
                        format_func=lambda d: f"{d:%d %B %Y}")
    if st.button("Explain this week", type="primary"):
        row = prices[prices["price_date"] == week].iloc[0]
        with st.spinner("Checking the notes…"):
            answer, notes = explain(row)
        st.session_state.result = (week.date(), answer, list(notes.get("source_url", [])))

    result = st.session_state.get("result")
    if result and result[0] == week.date():
        _, answer, links = result
        with st.container(border=True):
            st.write(answer)
            for link in links:
                st.markdown(f"[Read the source]({link})")
        yes, no = st.columns(2)
        helpful = None
        if yes.button("Helpful", use_container_width=True):
            helpful = True
        if no.button("Not helpful", use_container_width=True):
            helpful = False
        if helpful is not None:
            save_feedback(result[0], answer, helpful)
            st.success("Feedback saved.")









# import os
# import pandas as pd
# import streamlit as st
# from databricks import sql
# from databricks.sdk import WorkspaceClient
# from databricks.sdk.core import Config
# from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

# st.set_page_config(page_title="Malaysia fuel price tracker", page_icon="⛽", layout="wide")


# def query(statement, params=None):
#     cfg = Config()
#     with sql.connect(server_hostname=cfg.host,
#                      http_path=f"/sql/1.0/warehouses/{os.environ['WAREHOUSE_ID']}",
#                      credentials_provider=lambda: cfg.authenticate) as conn:
#         with conn.cursor() as cur:
#             cur.execute(statement, params)
#             return cur.fetchall_arrow().to_pandas()


# @st.cache_data(ttl=3600, show_spinner="Loading prices…")
# def load_prices():
#     df = query("SELECT * FROM workspace.fuel.fuel_gold ORDER BY price_date")
#     df["price_date"] = pd.to_datetime(df["price_date"])
#     return df


# def rm(value):
#     return "Not recorded" if pd.isna(value) else f"RM {value:.2f}"


# def explain(row):
#     week = row["price_date"].date()
#     notes = query("""SELECT * FROM workspace.fuel.price_notes
#         WHERE note_date BETWEEN date_sub(:w, 7) AND :w""", {"w": week})
#     if notes.empty:
#         return "No sourced note covers this week, so the reason isn’t known.", notes
#     reply = WorkspaceClient().serving_endpoints.query(
#         name=os.environ["ENDPOINT"],
#         messages=[
#             ChatMessage(role=ChatMessageRole.SYSTEM, content=
#                 "Explain in under 100 words using only the data given.\n"
#                 f"Price: {row.to_dict()}\nNotes: {notes.to_dict('records')}"),
#             ChatMessage(role=ChatMessageRole.USER, content="Why this RON95 price?")])
#     return reply.choices[0].message.content, notes


# prices = load_prices()
# latest = prices.iloc[-1]

# st.title("Malaysia fuel price tracker")
# st.caption(f"RON95, week of {latest['price_date']:%d %B %Y}. "
#            "Source: Ministry of Finance via data.gov.my (CC BY 4.0).")

# a, b, c = st.columns(3)
# change = latest["ron95_change"]
# a.metric("Unsubsidised, per litre", rm(latest["ron95"]),
#          None if pd.isna(change) else f"{change:+.2f} from last week",
#          delta_color="inverse", border=True)
# b.metric("BUDI95 price, per litre", rm(latest["ron95_budi95"]), border=True)
# c.metric("Difference, per litre", rm(latest["ron95"] - latest["ron95_budi95"]), border=True)

# trend, why = st.tabs(["Price trend", "Why did it change?"])

# with trend:
#     period = st.radio("Period", ["6 months", "1 year", "All"], index=1, horizontal=True)
#     months = {"6 months": 6, "1 year": 12}.get(period)
#     view = prices if months is None else prices[
#         prices["price_date"] >= latest["price_date"] - pd.DateOffset(months=months)]
#     chart = view.rename(columns={"ron95": "Unsubsidised", "ron95_budi95": "BUDI95"})
#     st.line_chart(chart, x="price_date", y=["Unsubsidised", "BUDI95"],
#                   color=["#C2410C", "#00695C"], x_label="Week", y_label="RM per litre")
#     with st.expander("See the weekly figures"):
#         st.dataframe(view.iloc[::-1], hide_index=True, use_container_width=True)

# with why:
#     week = st.selectbox("Week", prices["price_date"].iloc[::-1],
#                         format_func=lambda d: f"{d:%d %B %Y}")
#     if st.button("Explain this week", type="primary"):
#         row = prices[prices["price_date"] == week].iloc[0]
#         with st.spinner("Checking the notes…"):
#             answer, notes = explain(row)
#         with st.container(border=True):
#             st.write(answer)
#             for link in notes.get("source_url", []):
#                 st.markdown(f"[Read the source]({link})")



# import os
# import streamlit as st
# from databricks import sql
# from databricks.sdk import WorkspaceClient
# from databricks.sdk.core import Config
# from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

# cfg = Config()

# def query(statement, params=None):
#     with sql.connect(server_hostname=cfg.host,
#                      http_path=f"/sql/1.0/warehouses/{os.environ['WAREHOUSE_ID']}",
#                      credentials_provider=lambda: cfg.authenticate) as conn:
#         with conn.cursor() as cur:
#             cur.execute(statement, params)
#             return cur.fetchall_arrow().to_pandas()

# st.title("Malaysia RON95 tracker")
# prices = query("SELECT * FROM workspace.fuel.fuel_gold ORDER BY price_date")
# st.line_chart(prices, x="price_date", y="ron95")

# week = st.selectbox("Week", prices["price_date"].iloc[::-1])
# if st.button("Why this price?"):
#     price = prices[prices["price_date"] == week].to_string(index=False)
#     notes = query("""SELECT * FROM workspace.fuel.price_notes
#         WHERE note_date BETWEEN date_sub(:w, 7) AND :w""", {"w": week}).to_string(index=False)
#     reply = WorkspaceClient().serving_endpoints.query(
#         name=os.environ["ENDPOINT"],
#         messages=[
#             ChatMessage(role=ChatMessageRole.SYSTEM, content=
#                 "Use only the data given. Cite the source link. If there are no notes, "
#                 f"say you don't know the reason.\nPrice: {price}\nNotes: {notes}"),
#             ChatMessage(role=ChatMessageRole.USER, content="Explain this week's RON95 price.")])
#     st.write(reply.choices[0].message.content)











# **********************************
# import os
# import pandas as pd
# import streamlit as st
# from databricks import sql
# from databricks.sdk import WorkspaceClient
# from databricks.sdk.core import Config
# from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

# # ---------------------------------------------------------------- page setup
# st.set_page_config(
#     page_title="Malaysia RON95 Fuel Price Tracker",
#     page_icon="⛽",
#     layout="wide",
#     initial_sidebar_state="collapsed",
# )

# ACCENT = "#C2410C"   # unsubsidised RON95
# TEAL = "#00695C"     # BUDI95 subsidised

# st.markdown(
#     """
#     <style>
#       #MainMenu, footer { visibility: hidden; }
#       .block-container { padding-top: 2.4rem; padding-bottom: 2.5rem; max-width: 1160px; }

#       /* Header */
#       h1 { font-size: 2.05rem !important; font-weight: 700 !important;
#            letter-spacing: -0.02em; margin-bottom: 0.1rem; }
#       [data-testid="stCaptionContainer"] { opacity: 0.72; }

#       /* KPI cards */
#       [data-testid="stMetric"] {
#           background: rgba(255, 255, 255, 0.03);
#           border: 1px solid rgba(255, 255, 255, 0.12);
#           border-radius: 14px;
#           padding: 1.15rem 1.35rem;
#           box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25);
#       }
#       [data-testid="stMetricLabel"] p { font-size: 0.86rem; opacity: 0.75; }
#       [data-testid="stMetricValue"] { font-size: 1.95rem; font-weight: 700; }
#       [data-testid="stMetricDelta"] { font-size: 0.85rem; }

#       /* Tabs */
#       [data-testid="stTabs"] [data-baseweb="tab-list"] {
#           gap: 8px; border-bottom: 1px solid rgba(255, 255, 255, 0.12);
#       }
#       [data-testid="stTabs"] button {
#           font-weight: 600; font-size: 0.95rem;
#           color: rgba(255, 255, 255, 0.55);
#       }
#       [data-testid="stTabs"] button[aria-selected="true"] {
#           color: #FF4B4B !important;
#       }
#       [data-testid="stTabs"] button div p { margin-bottom: 0.35rem; }

#       /* Controls */
#       [data-testid="stRadio"] label { margin-right: 0.6rem; }
#       [data-testid="stRadio"] [data-baseweb="radio"] span:first-child {
#           background-color: transparent;
#       }

#       /* Data table */
#       [data-testid="stDataFrame"] {
#           border: 1px solid rgba(255, 255, 255, 0.1);
#           border-radius: 12px; overflow: hidden;
#       }

#       /* Footer */
#       .app-footer { opacity: 0.6; font-size: 0.82rem; margin-top: 2rem; }
#     </style>
#     """,
#     unsafe_allow_html=True,
# )


# # ------------------------------------------------------------ data access
# def query(statement, params=None):
#     cfg = Config()
#     with sql.connect(server_hostname=cfg.host,
#                      http_path=f"/sql/1.0/warehouses/{os.environ['WAREHOUSE_ID']}",
#                      credentials_provider=lambda: cfg.authenticate) as conn:
#         with conn.cursor() as cur:
#             cur.execute(statement, params)
#             return cur.fetchall_arrow().to_pandas()


# @st.cache_data(ttl=3600, show_spinner="Loading prices…")
# def load_prices():
#     df = query("SELECT * FROM workspace.fuel.fuel_gold ORDER BY price_date")
#     df["price_date"] = pd.to_datetime(df["price_date"])
#     return df


# def rm(value):
#     return "Not recorded" if pd.isna(value) else f"RM {value:.2f}"


# def explain(row):
#     week = row["price_date"].date()
#     notes = query("""SELECT * FROM workspace.fuel.price_notes
#         WHERE note_date BETWEEN date_sub(:w, 7) AND :w""", {"w": week})
#     if notes.empty:
#         return "No sourced note covers this week, so the reason isn’t known.", notes
#     reply = WorkspaceClient().serving_endpoints.query(
#         name=os.environ["ENDPOINT"],
#         messages=[
#             ChatMessage(role=ChatMessageRole.SYSTEM, content=
#                 "Explain in under 100 words using only the data given.\n"
#                 f"Price: {row.to_dict()}\nNotes: {notes.to_dict('records')}"),
#             ChatMessage(role=ChatMessageRole.USER, content="Why this RON95 price?")])
#     return reply.choices[0].message.content, notes


# # ------------------------------------------------------------------ page
# prices = load_prices()
# latest = prices.iloc[-1]

# st.title("Malaysia fuel price tracker")
# st.caption(f"RON95 · week of {latest['price_date']:%d %B %Y} · "
#            "Source: Ministry of Finance via data.gov.my (CC BY 4.0).")

# a, b, c = st.columns(3)
# change = latest["ron95_change"]
# a.metric("Unsubsidised, per litre", rm(latest["ron95"]),
#          None if pd.isna(change) else f"{change:+.2f} from last week",
#          delta_color="inverse", border=True)
# b.metric("BUDI95 price, per litre", rm(latest["ron95_budi95"]), border=True)
# c.metric("Difference, per litre", rm(latest["ron95"] - latest["ron95_budi95"]), border=True)

# trend, why = st.tabs(["Price trend", "Why did it change?"])

# with trend:
#     period = st.radio("Period", ["6 months", "1 year", "All"], index=1, horizontal=True,
#                       label_visibility="collapsed")
#     months = {"6 months": 6, "1 year": 12}.get(period)
#     view = prices if months is None else prices[
#         prices["price_date"] >= latest["price_date"] - pd.DateOffset(months=months)]
#     chart = view.rename(columns={"ron95": "Unsubsidised", "ron95_budi95": "BUDI95"})
#     st.line_chart(chart, x="price_date", y=["Unsubsidised", "BUDI95"],
#                   color=[ACCENT, TEAL], x_label="Week", y_label="RM per litre",
#                   height=420)
#     with st.expander("See the weekly figures"):
#         cols = [c_ for c_ in ["price_date", "ron95", "ron95_budi95", "ron95_change"]
#                 if c_ in view.columns]
#         table = view.iloc[::-1][cols]
#         st.dataframe(
#             table,
#             hide_index=True,
#             use_container_width=True,
#             column_config={
#                 "price_date": st.column_config.DateColumn("Week", format="DD MMM YYYY"),
#                 "ron95": st.column_config.NumberColumn("Unsubsidised (RM)", format="RM %.2f"),
#                 "ron95_budi95": st.column_config.NumberColumn("BUDI95 (RM)", format="RM %.2f"),
#                 "ron95_change": st.column_config.NumberColumn("Weekly change", format="%.2f"),
#             },
#         )

# with why:
#     week = st.selectbox("Week", prices["price_date"].iloc[::-1],
#                         format_func=lambda d: f"{d:%d %B %Y}")
#     if st.button("Explain this week", type="primary"):
#         row = prices[prices["price_date"] == week].iloc[0]
#         with st.spinner("Checking the weekly notes…"):
#             answer, notes = explain(row)
#         with st.container(border=True):
#             st.markdown(answer)
#             links = list(notes.get("source_url", [])) if not notes.empty else []
#             if links:
#                 st.caption("Sources")
#                 for link in links:
#                     st.markdown(f"[{link}]({link})")

# st.markdown(
#     '<div class="app-footer">Prices are set weekly by the Ministry of Finance. '
#     "Unsubsidised reflects the market reference price; BUDI95 is the subsidised "
#     "price paid at the pump.</div>",
#     unsafe_allow_html=True,
# )
