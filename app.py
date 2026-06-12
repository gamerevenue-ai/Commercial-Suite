# GameRevenue Enterprise — revenue intelligence for game pricing & promotion strategy.
# Branch: enterprise-game-revenue-platform (rebuild of the Steam Commercial Suite).
#
# Architecture: pages are thin presentation; all analytics live in src/
# (estimator, revenue_optimizer, pricing, similarity, insights, opportunities).

import streamlit as st

st.set_page_config(
    page_title="GameRevenue Enterprise",
    page_icon=":material/insights:",
    layout="wide",
    initial_sidebar_state="expanded",
)

pg = st.navigation({
    "": [
        st.Page("pages/0_Command_Center.py", title="Revenue Command Center",
                icon=":material/dashboard:", default=True),
    ],
    "Workbenches": [
        st.Page("pages/1_Pricing_Workbench.py", title="Pricing Strategy",
                icon=":material/payments:"),
        st.Page("pages/2_Promotion_Workbench.py", title="Promotion Strategy",
                icon=":material/event:"),
    ],
    "Intelligence": [
        st.Page("pages/3_Comp_Intelligence.py", title="Comp Intelligence",
                icon=":material/query_stats:"),
        st.Page("pages/4_Opportunity_Pipeline.py", title="Opportunity Pipeline",
                icon=":material/trending_up:"),
    ],
})
pg.run()
