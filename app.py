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



import os
import streamlit as st
from databricks import sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

cfg = Config()

def query(statement, params=None):
    with sql.connect(server_hostname=cfg.host,
                     http_path=f"/sql/1.0/warehouses/{os.environ['WAREHOUSE_ID']}",
                     credentials_provider=lambda: cfg.authenticate) as conn:
        with conn.cursor() as cur:
            cur.execute(statement, params)
            return cur.fetchall_arrow().to_pandas()

st.title("Malaysia RON95 tracker")
prices = query("SELECT * FROM workspace.fuel.fuel_gold ORDER BY price_date")
st.line_chart(prices, x="price_date", y="ron95")

week = st.selectbox("Week", prices["price_date"].iloc[::-1])
if st.button("Why this price?"):
    price = prices[prices["price_date"] == week].to_string(index=False)
    notes = query("""SELECT * FROM workspace.fuel.price_notes
        WHERE note_date BETWEEN date_sub(:w, 7) AND :w""", {"w": week}).to_string(index=False)
    reply = WorkspaceClient().serving_endpoints.query(
        name=os.environ["ENDPOINT"],
        messages=[
            ChatMessage(role=ChatMessageRole.SYSTEM, content=
                "Use only the data given. Cite the source link. If there are no notes, "
                f"say you don't know the reason.\nPrice: {price}\nNotes: {notes}"),
            ChatMessage(role=ChatMessageRole.USER, content="Explain this week's RON95 price.")])
    st.write(reply.choices[0].message.content)
