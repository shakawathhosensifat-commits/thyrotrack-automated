"""Hosted ThyroTrack research demo. Synthetic data only, no personal data or USB input."""
import io,json,datetime,wave
from xml.sax.saxutils import escape
import streamlit as st
import numpy as np
import pandas as pd
from scipy.signal import welch
from cloud_model import synthetic,evaluate

st.set_page_config(page_title="ThyroTrack | Research Studio",page_icon="🩺",layout="wide")
st.title("ThyroTrack 6 · Multimodal ML Studio")
st.caption("Voice · hand tremor · neck surface distance | automated synthetic research pipeline")
st.warning("Synthetic demonstration only. Models have not been clinically validated. Do not use outputs for diagnosis, treatment or as laboratory measurements.")
st.sidebar.header("Research workspace")
st.sidebar.info("Cloud demo generates artificial signals. Real ESP32 recordings require the private local edition. No participant uploads or identifying fields.")
st.sidebar.metric("Internal CV accuracy","45.8%")
st.sidebar.caption("Balanced accuracy 41.5% · 60 participants · 205 features · no external validation")
st.sidebar.caption("T4 regression is not fitted; TSH and FT4 failed internal validation.")
if st.sidebar.button("Reset demo"):st.session_state.pop("result",None);st.rerun()
for c,(name,value) in zip(st.columns(3),[("Voice PCM16","64,000"),("Tremor","1,000"),("Neck distance","10")]):c.metric(name,value+" samples")
if st.button("Run complete automated demonstration",type="primary"):
    progress=st.progress(0,text="Generating synthetic signals")
    try:
        x,a,d=synthetic()
        progress.progress(30,text="Extracting 205 multimodal features and evaluating fitted models")
        y,f,s,h=evaluate(x,a,d)
        if not np.all(np.isfinite(s)) or not np.all(np.isfinite(h)):raise ValueError("Nonfinite model output")
        st.session_state["result"]=(x,a,d,y,f,s,h,datetime.datetime.now(datetime.timezone.utc).isoformat())
        progress.progress(100,text="Demonstration complete")
    except Exception as exc:
        st.error("Research pipeline failed: "+str(exc))
if "result" not in st.session_state:
    st.info("Select Run complete automated demonstration to generate all three signals, execute the actual fitted linear models, and download an investigator report.")
    st.stop()
x,a,d,y,f,s,h,stamp=st.session_state["result"]
labels=["Normal-like","Hyperthyroid-like","Hypothyroid-like"]
report={"source":"synthetic demonstration; not a patient","time_utc":stamp,"highest_scoring_research_class":labels[int(np.argmax(s))],"uncalibrated_scores":dict(zip(labels,map(float,s))),"experimental_raw_outputs":{"TSH":float(h[0]),"FT4":float(h[1]),"T4":None},"units":{"TSH":"uIU/mL (unverified convention)","FT4":"ng/dL (unverified convention)","T4":"unavailable"},"participant_facing_status":"Inconclusive: model validation not met","validation":{"classification_accuracy":0.4576271186440678,"balanced_accuracy":0.41480481831359023,"majority_baseline":0.4576271186440678,"TSH_log10_R2":-16.40328085928351,"FT4_log10_R2":-0.12461983733715476,"T4":"not fitted"}}
st.subheader("Experimental results")
st.info("Highest-scoring class: "+report["highest_scoring_research_class"]+" · not a patient classification")
st.caption("Participant-facing result: Inconclusive. Raw outputs below are for investigator demonstration only.")
for c,k,v in zip(st.columns(3),["TSH","FT4","T4"],[h[0],h[1],None]):
    c.metric(k,"Not fitted" if v is None else f"{v:.5g}")
    c.caption(report["units"][k]+" · unvalidated")
tabs=st.tabs(["Model explorer","Voice & acoustics","Tremor","Neck surface","Features","Validation","Export"])
with tabs[0]:
    st.bar_chart(pd.Series(s,index=labels,name="Uncalibrated class score"))
    st.caption("These are model scores, not disease probabilities. Classifier performs no better than the majority baseline.")
with tabs[1]:
    st.line_chart(pd.DataFrame({"time (s)":np.arange(len(x))[::32]/16000,"PCM16":x[::32]}).set_index("time (s)"))
    st.line_chart(pd.Series(y[::16],index=np.arange(len(y))[::16]/16000,name="Filtered, segmented audio"))
    wav=io.BytesIO()
    with wave.open(wav,"wb") as w:w.setparams((1,2,16000,0,"NONE","not compressed"));w.writeframes(x.astype("<i2").tobytes())
    st.audio(wav.getvalue(),format="audio/wav")
with tabs[2]:
    st.line_chart(pd.DataFrame(a[:,:3],columns=["ax","ay","az"],index=np.arange(len(a))/100))
    st.line_chart(pd.DataFrame(a[:,3:],columns=["gx","gy","gz"],index=np.arange(len(a))/100))
    freq,power=welch(np.linalg.norm(a[:,:3],axis=1),fs=100,nperseg=256)
    st.line_chart(pd.Series(power,index=freq,name="Acceleration PSD"))
with tabs[3]:
    st.line_chart(pd.Series(d,name="Surface distance (mm)"))
    st.metric("Median distance",f"{np.median(d):.1f} mm")
    st.caption("External surface distance is not thyroid gland size.")
with tabs[4]:
    df=pd.DataFrame(list(f.items()),columns=["Feature","Value"])
    search=st.text_input("Find feature")
    st.dataframe(df[df.Feature.str.contains(search,case=False,regex=False)],hide_index=True)
    st.download_button("Download synthetic feature CSV",df.to_csv(index=False),"synthetic_features.csv")
with tabs[5]:
    st.table(pd.DataFrame([["Classification","45.8% accuracy; 41.5% balanced",59],["TSH","log10 R² −16.403",54],["FT4","log10 R² −0.125",27],["T4","Insufficient data",17]],columns=["Target","Internal validation","Participants"]))
    st.caption("Patient-level five-fold internal CV on 121 usable trials (60 participants); early-fusion linear baseline. Single-trial inference is not equivalent to participant-mean training. No clinical validation. Cloud coefficients are a float32 conversion of the fitted models.")
with tabs[6]:
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    styles=getSampleStyleSheet();out=io.BytesIO()
    def p(t,style="BodyText"):return Paragraph(escape(str(t)),styles[style])
    rows=[["Target","Raw experimental output"],["Highest scoring class",report["highest_scoring_research_class"]],*[[k,f"{v:.5f}"] for k,v in zip(labels,s)],["TSH",f"{h[0]:.5g} (unit unverified)"],["FT4",f"{h[1]:.5g} (unit unverified)"],["T4","Not fitted"]]
    table=Table([[p(v) for v in row] for row in rows],colWidths=[165,310]);table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#DCEFEA")),("VALIGN",(0,0),(-1,-1),"TOP"),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F3F6F7")])]))
    SimpleDocTemplate(out,pagesize=A4).build([p("ThyroTrack 6 | Investigator report","Title"),p("SYNTHETIC DEMONSTRATION — NOT A PATIENT","Heading2"),p(stamp),p("Research only: not a diagnosis or measured laboratory value."),Spacer(1,12),p("64,000 voice samples · 1,000 tremor samples · 10 neck distance readings"),Spacer(1,12),table,Spacer(1,12),p("Participant-facing status: Inconclusive — validation not met."),p("Internal classification accuracy 45.8%; balanced accuracy 41.5%; majority baseline 45.8%. TSH and FT4 regression failed validation. T4 not fitted. No external validation.")])
    st.download_button("Download investigator PDF",out.getvalue(),"thyrotrack_synthetic_report.pdf",mime="application/pdf",type="primary")
    st.download_button("Download research JSON",json.dumps(report,indent=2),"thyrotrack_synthetic_report.json",mime="application/json")
    st.download_button("Download voice WAV",wav.getvalue(),"synthetic_voice.wav",mime="audio/wav")
