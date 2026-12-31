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
