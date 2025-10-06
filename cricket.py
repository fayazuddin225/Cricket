"""
Streamlit app: ODI Match PDF Report Generator
Path used: D:\ODI_Match_info.csv

Features:
- Load CSV from given path (or upload via UI)
- Filter matches by teams, year range, venue
- Show summary statistics and charts
- Generate a PDF report containing selected filters, summary table and charts
- Download the generated PDF

Required packages:
pip install streamlit pandas matplotlib reportlab
# Optional: pip install groq  (if you want to use the Groq Python client for remote queries)

Note: If you run on Windows and streamlit cannot access D:\ path in deployed environments, use the Upload button.
"""
import os
import sys
import matplotlib.pyplot as plt

import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import utils
import io
import tempfile
import os
from datetime import datetime

st.set_page_config(page_title="ODI Match PDF Report Generator", layout="wide")

st.title("ODI Match PDF Report Generator")

# --- Data loader ---
DEFAULT_PATH = (r"cricket/ODI_Match_info.csv")
use_default = st.checkbox(f"Load default dataset from {DEFAULT_PATH}", value=True)

uploaded_file = st.file_uploader("Or upload a CSV file (columns: date, team1, team2, venue, city, runs_team1, runs_team2, winner, etc.)", type=["csv"]) 

@st.cache_data
def load_data(path=None, uploaded=None):
    if uploaded is not None:
        df = pd.read_csv(uploaded)
    else:
        df = pd.read_csv(path)
    # try to parse dates
    for c in df.columns:
        if 'date' in c.lower():
            try:
                df['match_date'] = pd.to_datetime(df[c], errors='coerce')
            except Exception:
                df['match_date'] = pd.NaT
            break
    return df

if use_default and uploaded_file is None:
    try:
        df = load_data(path=DEFAULT_PATH, uploaded=None)
    except Exception as e:
        st.error(f"Could not read default path: {e}. Please upload CSV or uncheck the box.")
        df = pd.DataFrame()
elif uploaded_file is not None:
    df = load_data(path=None, uploaded=uploaded_file)
else:
    df = pd.DataFrame()

if df.empty:
    st.warning("No dataset loaded yet. Please upload a CSV or provide a valid default path.")
    st.stop()

st.success(f"Loaded dataset with {len(df)} rows and {len(df.columns)} columns")

# Basic clean/prepare
if 'match_date' not in df.columns:
    df['match_date'] = pd.NaT

# Add year column if possible
df['year'] = df['match_date'].dt.year

# UI filters
with st.sidebar:
    st.header('Filters')
    teams = sorted(set(df.get('team1', pd.Series()).dropna().astype(str).unique()).union(set(df.get('team2', pd.Series()).dropna().astype(str).unique())))
    team_filter = st.multiselect('Team (matches where team was playing)', teams, default=None)
    years = sorted(df['year'].dropna().unique().astype(int)) if not df['year'].dropna().empty else []
    year_min, year_max = (int(min(years)), int(max(years))) if years else (None, None)
    if years:
        year_range = st.slider('Year range', min_value=int(years[0]), max_value=int(years[-1]), value=(int(years[0]), int(years[-1])))
    else:
        year_range = (None, None)
    venue_filter = st.text_input('Venue contains (text search)')
    limit = st.number_input('Max rows to preview', min_value=10, max_value=10000, value=500)

# Apply filters
df_filtered = df.copy()
if team_filter:
    df_filtered = df_filtered[(df_filtered['team1'].isin(team_filter)) | (df_filtered['team2'].isin(team_filter))]
if year_range and year_range[0] is not None:
    df_filtered = df_filtered[df_filtered['year'].between(year_range[0], year_range[1])]
if venue_filter:
    v = venue_filter.lower()
    df_filtered = df_filtered[df_filtered.get('venue', df_filtered.get('stadium', '')) .astype(str).str.lower().str.contains(v)]

st.subheader('Filtered data preview')
st.dataframe(df_filtered.head(int(limit)))

# Summary statistics
st.subheader('Summary statistics')
col1, col2, col3 = st.columns(3)

with col1:
    st.metric('Matches (filtered)', len(df_filtered))
with col2:
    winners = df_filtered['winner'].value_counts(dropna=True)
    top_winner = winners.index[0] if not winners.empty else 'N/A'
    st.metric('Top winner', str(top_winner))
with col3:
    years_covered = f"{int(df_filtered['year'].min())} - {int(df_filtered['year'].max())}" if not df_filtered['year'].dropna().empty else 'N/A'
    st.metric('Years', years_covered)

# Charts
st.subheader('Charts')

# Matches per year
fig1, ax1 = plt.subplots()
mpy = df_filtered.groupby('year').size()
mpy.plot(kind='bar', ax=ax1)
ax1.set_title('Matches per year')
ax1.set_xlabel('Year')
ax1.set_ylabel('Matches')
st.pyplot(fig1)

# Top venues
fig2, ax2 = plt.subplots()
top_venues = df_filtered['venue'].value_counts().head(10)
top_venues.plot(kind='bar', ax=ax2)
ax2.set_title('Top 10 Venues (filtered)')
ax2.set_xlabel('Venue')
ax2.set_ylabel('Matches')
st.pyplot(fig2)

# If runs columns exist, show runs distribution
runs_cols = [c for c in df_filtered.columns if 'runs' in c.lower()]
if runs_cols:
    fig3, ax3 = plt.subplots()
    df_filtered[runs_cols[0]].dropna().hist(bins=20, ax=ax3)
    ax3.set_title(f'Distribution of {runs_cols[0]}')
    st.pyplot(fig3)

# --- PDF generation ---
st.header('Generate PDF report')
report_title = st.text_input('Report title', value='ODI Matches Report')
include_charts = st.checkbox('Include charts in PDF', value=True)
include_table = st.checkbox('Include top summary table', value=True)

if st.button('Generate PDF'):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    story = []
    story.append(Paragraph(report_title, styles['Title']))
    story.append(Spacer(1, 12))
    story.append(Paragraph(f'Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}', styles['Normal']))
    story.append(Spacer(1, 12))

    # Filters summary
    filters_text = f"Filters applied: Teams={team_filter if team_filter else 'ALL'}, Years={year_range}, Venue contains='{venue_filter or ''}'"
    story.append(Paragraph(filters_text, styles['Normal']))
    story.append(Spacer(1, 12))

    if include_table:
        # small summary table: top winners and counts
        winner_counts = df_filtered['winner'].value_counts().reset_index()
        winner_counts.columns = ['winner', 'count']
        data = [winner_counts.columns.tolist()] + winner_counts.head(20).values.tolist()
        t = Table(data)
        story.append(Paragraph('Top winners (filtered)', styles['Heading2']))
        story.append(t)
        story.append(Spacer(1, 12))

    # Save charts to temporary files and include
    tmp_files = []
    if include_charts:
        # save matplotlib figs to temp files
        for i, fig in enumerate([fig1, fig2] + ([fig3] if runs_cols else [])):
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.png')
            fig.savefig(tmp.name, bbox_inches='tight')
            tmp_files.append(tmp.name)
            tmp.close()

        for img_path in tmp_files:
            # scale image to fit A4 width
            try:
                img = utils.ImageReader(img_path)
                iw, ih = img.getSize()
                max_width = A4[0] - 2*72  # 1-inch margins
                scale = min(1, max_width/iw)
                im = Image(img_path, width=iw*scale, height=ih*scale)
                story.append(im)
                story.append(Spacer(1,12))
            except Exception as e:
                story.append(Paragraph(f'Could not include chart {img_path}: {e}', styles['Normal']))

    # Build PDF
    doc.build(story)
    buffer.seek(0)

    # cleanup tmp files
    for p in tmp_files:
        try:
            os.unlink(p)
        except Exception:
            pass

    st.success('PDF generated')
    st.download_button('Download PDF', data=buffer, file_name='odi_matches_report.pdf', mime='application/pdf')

# --- Optional: GROQ example (for remote querying) ---
'''st.sidebar.markdown('---')
st.sidebar.subheader('Optional: GROQ example')
st.sidebar.markdown('If you want to query a remote Sanity dataset or use the groq Python client, install `groq` and provide your API key. Example usage:')
from groq import gorq
client = Client(api_key="YOUR_API_KEY")
res = client.query("*[_type == \"match\"]{date,team1,team2,venue}")'''



st.sidebar.caption('GROQ is a query language (Sanity.io) and there is also a `groq` Python client. This is optional for local CSV workflows.')

# End
