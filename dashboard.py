"""Local SQLite dashboard. Read-only: opening this page never refreshes APIs or executes orders."""
import json
import pandas as pd
import streamlit as st
from nba_platform.config import load_config, today
from nba_platform.storage import connect
from nba_platform.predictions import freshness_issues

st.set_page_config(page_title='NBA Trader',layout='wide')
st.title('NBA Trader')
st.caption('PAPER ONLY · Live execution disabled · Point projections are not trade recommendations')
config=load_config()


def read_table(name):
    with connect(config['database'],readonly=True) as conn:
        exists=conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone()
        if not exists: return pd.DataFrame()
        return pd.read_sql_query(f'SELECT * FROM {name}',conn)


def show(frame, message='No records yet.'):
    if frame.empty: st.info(message)
    else: st.dataframe(frame,hide_index=True,use_container_width=True)


def filters(frame, prefix):
    if frame.empty: return frame
    frame=frame.copy()
    date_column=next((c for c in ('game_date','created_at','generated_at') if c in frame),None)
    if date_column:
        parsed=pd.to_datetime(frame[date_column],utc=True,errors='coerce').dt.date
        valid=parsed.dropna()
        if not valid.empty:
            selected=st.date_input('Date range',value=(valid.min(),valid.max()),key=prefix+'dates')
            if isinstance(selected,(tuple,list)) and len(selected)==2:
                frame=frame.loc[(parsed>=selected[0])&(parsed<=selected[1])]
    cols=['player_name','team_name','opponent_team_name','prediction_stage','market_id','prop_type',
          'prop_line','mode','status','model_version','strategy_version']
    with st.expander('Filters'):
        for col in cols:
            if col not in frame: continue
            choices=sorted(frame[col].dropna().astype(str).unique())
            if choices:
                chosen=st.multiselect(col.replace('_',' ').title(),choices,key=prefix+col)
                if chosen: frame=frame[frame[col].astype(str).isin(chosen)]
    return frame


try:
    fresh=read_table('data_freshness'); models=read_table('model_registry')
    games=read_table('schedule_games'); predictions=read_table('predictions')
    opportunities=read_table('opportunities'); trades=read_table('trades')
    events=read_table('events'); runs=read_table('pipeline_runs'); decisions=read_table('decisions')
    with connect(config['database'],readonly=True) as conn:
        db_status=conn.execute('PRAGMA quick_check').fetchone()[0]
except Exception as exc:
    st.error(f'Database unavailable: {exc}')
    st.stop()

tabs=st.tabs(['System status','Upcoming games','Player projections','Prediction history','Opportunities',
              'Open positions','Completed trades','Performance','Analysis','Rejected opportunities'])
with tabs[0]:
    st.metric('Database',db_status)
    if models.empty: st.warning('No model registered yet. Run python run_daily.py.')
    else: show(models[models.active==1][['model_version','model_name','feature_version','validation_mae','validation_notes']])
    issues=freshness_issues(config,fresh.to_dict('records'),('games','advanced','injuries','schedule','rosters'))
    for issue in issues: st.warning(issue)
    if not issues: st.success('Required data refreshes are current.')
    st.caption('Market data is not connected. Probabilities are unavailable until a calibrated model is added.')
    show(fresh)
    st.subheader('Pipeline health'); show(runs.tail(20))
    st.subheader('Recent warnings and errors')
    show(events[events.level.isin(['ERROR','WARNING'])].tail(50) if not events.empty else events)
with tabs[1]:
    upcoming=games[(games.game_date>=str(today(config))) & games.status_state.isin(['scheduled','delayed'])] if not games.empty else games
    show(upcoming.drop(columns=['raw_json'],errors='ignore'))
    st.caption('Games with unknown tipoff times are displayed but cannot receive pregame predictions.')
with tabs[2]:
    current=predictions.sort_values('generated_at').drop_duplicates(['game_id','player_id','prediction_stage'],keep='last') if not predictions.empty else predictions
    if not current.empty:
        current=current[(current.status=='SUCCESS') & (current.game_date>=str(today(config)))]
        if not current.empty:
            context=pd.json_normalize(current.features_json.map(lambda v:json.loads(v or '{}'))).set_axis(current.index)
            desired=['last5_ppg','last10_ppg','last20_ppg','last10_minutes','minutes_trend_3_vs_10',
                     'team_last10_points','opponent_last10_points_allowed','team_last10_pace','opponent_last10_pace']
            current=current.join(context[[c for c in desired if c in context]])
    show(filters(current.drop(columns=['features_json','freshness_json','input_hash'],errors='ignore'),'projections'))
with tabs[3]:
    history=filters(predictions,'history'); show(history.drop(columns=['features_json','freshness_json'],errors='ignore'))
    if not history.empty:
        selected=st.selectbox('Inspect prediction',history.prediction_id)
        row=history[history.prediction_id==selected].iloc[0]
        st.json({'features':json.loads(row.features_json or '{}'),'source_timestamps':json.loads(row.freshness_json),
                 'injury_status':row.injury_status,'reason':row.skip_reason})
with tabs[4]:
    show(filters(opportunities,'opportunities'),'No market comparisons yet. Every valid prediction is stored independently.')
    st.subheader('Decision audit trail'); show(decisions)
with tabs[5]:
    show(filters(trades[trades.status.isin(['OPEN','PARTIAL','FILLED'])] if not trades.empty else trades,'open'))
with tabs[6]:
    show(filters(trades[trades.status.isin(['CLOSED','SETTLED'])] if not trades.empty else trades,'closed'))
with tabs[7]:
    mode=st.selectbox('Performance mode',['PAPER','LIVE'])
    scoped=trades[trades['mode']==mode] if not trades.empty else trades
    scoped=filters(scoped,'performance')
    if scoped.empty: st.info(f'No {mode} trades. Performance is unavailable.')
    else:
        completed=scoped[scoped.status.isin(['CLOSED','SETTLED'])]
        pnl=pd.to_numeric(completed.realized_pnl,errors='coerce').sum(min_count=1)
        risk=pd.to_numeric(completed.amount_risked,errors='coerce').sum(min_count=1)
        wins=int((completed.result=='WIN').sum()); losses=int((completed.result=='LOSS').sum())
        metrics={'Total trades':len(scoped),'Wins':wins,'Losses':losses,
                 'Win rate':wins/(wins+losses) if wins+losses else None,'Realized P/L':pnl,
                 'ROI':pnl/risk if pd.notna(risk) and risk>0 else None,'Settled amount risked':risk,
                 'Average edge':scoped.edge.mean(),'Average entry price':scoped.entry_price.mean(),
                 'Open positions':int(scoped.status.isin(['OPEN','PARTIAL','FILLED']).sum()),'Completed':len(completed)}
        show(pd.DataFrame([metrics]))
        curve=completed.dropna(subset=['settled_at','realized_pnl']).sort_values('settled_at')
        if not curve.empty: st.line_chart(curve.set_index('settled_at').realized_pnl.cumsum())
with tabs[8]:
    analysis=filters(trades,'analysis')
    if analysis.empty: st.info('No trade data available for analysis. Historical market replay requires stored price snapshots.')
    else:
        analysis=analysis.copy()
        analysis['edge_bucket']=pd.cut(analysis.edge,[-float('inf'),0,.05,.10,.15,float('inf')],
                                        labels=['Negative','0–5%','5–10%','10–15%','15%+'])
        group=st.selectbox('Break down by',['edge_bucket','player_name','team_id','opponent_team_id','prop_type',
                 'prop_line','prediction_stage','model_version','strategy_version','injury_status','is_home'])
        show(analysis.groupby(['mode',group],dropna=False,observed=True).agg(trades=('trade_id','size'),
             realized_pnl=('realized_pnl',lambda s:s.sum(min_count=1))).reset_index())
with tabs[9]:
    rejected=opportunities[(opportunities.rejection_reason.notna()) | (opportunities.strategy_decision=='REJECT') |
                          (opportunities.risk_decision=='REJECT')] if not opportunities.empty else opportunities
    show(filters(rejected,'rejected'))
