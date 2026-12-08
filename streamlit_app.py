"""Hosted synthetic and consenting operator hardware-test research demo. No patient records."""
import io,json,datetime,wave,hashlib
from pathlib import Path
from xml.sax.saxutils import escape
import streamlit as st
import numpy as np
import pandas as pd
from scipy.signal import welch
from cloud_model import synthetic,evaluate
from hormone_pattern import hormone_pattern


def voice_quality(raw):
    peak=int(np.max(np.abs(raw)))
    rms=float(np.sqrt(np.mean(raw**2)))
    clip=int(np.sum(np.abs(raw)>=32760))
    ac_rms=float(np.std(raw))
    flag="NO_VARIABLE_SIGNAL" if np.ptp(raw)==0 else "CLIPPING_REVIEW" if clip>64 else "LOW_SIGNAL_REVIEW" if peak<500 or rms<100 else "CHECK_WAVEFORM"
    return dict(peak=peak,rms=rms,ac_rms=ac_rms,clip=clip,flag=flag)

def safe_evaluate(x,a,d):
    y,f,s,h=evaluate(x,a,d)
    if not np.all(np.isfinite(s)) or not np.all(np.isfinite(h)):
        raise ValueError("Nonfinite model output")
    return y,f,s,h

st.set_page_config(page_title="ThyroTrack | Research Studio",page_icon="🩺",layout="wide")
st.title("ThyroTrack 6.5 · Multimodal ML Studio")
st.caption("Voice · hand tremor · neck surface distance | automated research pipeline")
st.warning("Synthetic demo or consenting operator hardware test only. No patient recordings on this public deployment. Models have not been clinically validated. Do not use outputs for diagnosis, treatment or as laboratory measurements.")
st.sidebar.header("Research workspace")
st.sidebar.info("Live hardware test uses Web Serial and sends captured signals to the Streamlit server for inference. Do not record patients or enter identifying information here. For participant studies, use the private local edition.")
st.sidebar.metric("Internal CV accuracy","45.8%")
st.sidebar.caption("Balanced accuracy 41.5% · 60 participants · 205 features · no external validation")
st.sidebar.caption("T4 regression is not fitted; TSH and FT4 failed internal validation.")
def clear_acquisition():
    for k in ("result","neck_quality","model_error"):
        st.session_state.pop(k,None)
mode=st.sidebar.radio("Acquisition mode",["Synthetic demonstration","Live ESP32 hardware test"],on_change=clear_acquisition)
if st.sidebar.button("Clear session"):
    clear_acquisition()
    st.rerun()
for c,(name,value) in zip(st.columns(3),[("Voice PCM16","64,000"),("Tremor","1,000"),("Neck distance","10")]):c.metric(name,value+" samples")
if mode=="Synthetic demonstration" and st.button("Run complete automated demonstration",type="primary"):
    progress=st.progress(0,text="Generating synthetic signals")
    try:
        x,a,d=synthetic()
        progress.progress(30,text="Extracting 205 multimodal features and evaluating fitted models")
        y,f,s,h=evaluate(x,a,d)
        if not np.all(np.isfinite(s)) or not np.all(np.isfinite(h)):raise ValueError("Nonfinite model output")
        st.session_state["result"]=(x,a,d,y,f,s,h,datetime.datetime.now(datetime.timezone.utc).isoformat(),"synthetic demonstration; not a patient")
        progress.progress(100,text="Demonstration complete")
    except Exception as exc:
        st.error("Research pipeline failed: "+str(exc))
if mode=="Live ESP32 hardware test":
    st.subheader("Live USB acquisition")
    st.caption("Desktop Edge or Chrome · existing firmware · 115200 baud. Close any other serial connection first. Start each measurement when ready. Weak voice recordings can be previewed, retried or retained for acquisition review. Neck retries preserve voice and tremor.")
    st.warning("Use your own consenting operator/test signals only, not patient recordings. Audio can be identifying. Captures are transmitted to this public cloud service for processing; the app does not intentionally save them to disk. Hosting-provider handling is not independently verified.")
    if not hasattr(st.components,"v2"):
        st.error("Streamlit components v2 is unavailable. Upgrade Streamlit to at least 1.51.")
        st.stop()
    html="""<div class="serial-panel"><label><input type="checkbox" class="consent"> I am a consenting adult operator, using only my own test signals, and agree to send them to this cloud app. No patient data.</label><label><input type="checkbox" class="surface"> Uncovered neck surface with consent, fixed sensor holder; no pressure on neck.</label><div class="controls"><button class="start" disabled>Connect ESP32 &amp; run live test</button><button class="cancel" disabled>Cancel</button></div><progress max="100" value="0"></progress><p class="status" role="status">Connect USB to start.</p></div>"""
    css=""" .serial-panel{padding:16px;border:1px solid #b7cecc;border-radius:12px}.serial-panel label{display:block;margin:8px 0;font-size:14px}.controls{display:flex;gap:12px;margin:16px 0;flex-wrap:wrap}button{border:1px solid #087f78;border-radius:8px;padding:11px 16px;font:inherit;cursor:pointer}.start{background:#087f78;color:white}.cancel{background:white;color:#16343e}button:disabled{opacity:.45;cursor:not-allowed}progress{width:100%;accent-color:#087f78}.status{font-size:14px} """
    component=st.components.v2.component("thyrotrack_serial_capture",html=html,css=css,js=(Path(__file__).parent/"serial_capture.js").read_text(encoding="utf-8"))
    event=component(key="live_capture",on_capture_change=lambda:None)
    payload=event.capture
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest() if payload is not None else None
    if digest is not None and digest!=st.session_state.get("last_capture_digest"):
        st.session_state["last_capture_digest"]=digest
        clear_acquisition()
        with st.spinner("Checking captured signals and executing research models…"):
            try:
                if not isinstance(payload,dict) or payload.get("consented") is not True or payload.get("uncovered") is not True:
                    raise ValueError("Required hardware-test consent/protocol missing")
                if any(not isinstance(payload.get(k),list) or len(payload[k])!=n for k,n in [("voice",64000),("tremor",1000),("elapsed_ms",1000),("neck",10)]):
                    raise ValueError("Invalid sample counts")
                raw=np.asarray(payload["voice"],dtype=float)
                a=np.asarray(payload["tremor"],dtype=float)
                neck_raw=payload["neck"]
                neck_status=payload.get("neck_status",["OK"]*10)
                if not isinstance(neck_status,list) or len(neck_status)!=10 or any(status not in ("OK","INVALID") for status in neck_status):
                    raise ValueError("Invalid neck status records")
                valid_indices=[]
                valid_values=[]
                for index,(value,status) in enumerate(zip(neck_raw,neck_status)):
                    if status=="OK":
                        if isinstance(value,bool) or not isinstance(value,(int,float)) or not np.isfinite(value) or value!=int(value) or not 20<=value<=1200:
                            raise ValueError(f"Invalid distance at neck reading {index+1}")
                        valid_indices.append(index)
                        valid_values.append(value)
                    elif value is not None:
                        raise ValueError("Invalid neck readings must be missing, not fabricated")
                if len(valid_values)<8:
                    raise ValueError("Fewer than 8 of 10 valid neck readings; repeat neck capture")
                d=np.asarray(valid_values,dtype=float)
                t=np.asarray(payload["elapsed_ms"],dtype=float)
                if raw.shape!=(64000,) or a.shape!=(1000,6) or not 8<=len(d)<=10 or d.ndim!=1 or t.shape!=(1000,) or not all(np.isfinite(v).all() for v in (raw,a,d,t)):
                    raise ValueError("Invalid signal shape or non-finite values")
                if np.any(raw!=np.trunc(raw)) or np.any(raw< -32768) or np.any(raw>32767):
                    raise ValueError("Invalid PCM16 values")
                quality=voice_quality(raw)
                if t[0]<0 or np.any(np.diff(t)<=0) or not 8000<=t[-1]-t[0]<=12000 or np.any((d<20)|(d>1200)):
                    raise ValueError("Tremor timing or neck distance outside capture protocol")
                x=raw.astype("<i2")
                y,f,s,h=np.array([],dtype=float),{},None,None
                if quality["flag"]=="CHECK_WAVEFORM":
                    try:
                        y,f,s,h=safe_evaluate(x,a,d)
                    except Exception as exc:
                        st.session_state["model_error"]=type(exc).__name__+": "+str(exc)[:300]
                        st.warning("Acquisition retained; model execution failed. See Model explorer.")
                st.session_state["neck_quality"]={"received":10,"valid":len(d),"valid_indices":valid_indices,"readings":[{"index":i,"value_mm":value,"status":status} for i,(value,status) in enumerate(zip(neck_raw,neck_status))]}
                st.session_state["result"]=(x,a,d,y,f,s,h,datetime.datetime.now(datetime.timezone.utc).isoformat(),"live ESP32 consenting operator hardware test; not a patient")
            except Exception as exc:
                st.error("Live research pipeline withheld: "+str(exc))

if "result" not in st.session_state:
    st.info("Start the selected acquisition mode to execute the fitted linear models and generate an investigator report.")
    st.stop()
x,a,d,y,f,s,h,stamp,source=st.session_state["result"]
quality=voice_quality(x.astype(float))
model_ready=s is not None and h is not None
model_error=st.session_state.get("model_error")
if model_ready:
    inference_status="Executed — experimental outputs only"
elif quality["flag"] in ("NO_VARIABLE_SIGNAL","CLIPPING_REVIEW"):
    inference_status="Withheld — constant or excessively clipped audio"
elif model_error:
    inference_status="Execution failed — retry available"
elif quality["flag"]=="LOW_SIGNAL_REVIEW":
    inference_status="Awaiting voice review and explicit exploratory analysis"
else:
    inference_status="Not evaluated — retry available"
file_prefix="synthetic" if source.startswith("synthetic") else "operator_hardware_test"
st.caption("Acquisition source: "+source)
st.write(f"Voice quality: {quality['flag']} | Peak {quality['peak']} | RMS {quality['rms']:.1f} | Clipped {quality['clip']}")
if quality["flag"]!="CHECK_WAVEFORM":
    st.warning("Flagged voice quality: repeat or review. Any exploratory outputs are not valid clinical estimates.")
neck_quality=st.session_state.get("neck_quality") if not source.startswith("synthetic") else None
if neck_quality is None:
    neck_quality={"received":10,"valid":len(d),"valid_indices":list(range(len(d))),"readings":[{"index":i,"value_mm":float(v),"status":"OK"} for i,v in enumerate(d)]}
st.caption(f"Neck quality: {neck_quality['valid']}/10 valid readings. Invalid values are excluded, not replaced.")
labels=["Normal-like","Hyperthyroid-like","Hypothyroid-like"]
report={"inference_status":inference_status,"voice_acquisition":quality,"model_executed":bool(model_ready),"neck_acquisition":neck_quality,"source":source,"time_utc":stamp,"highest_scoring_research_class":labels[int(np.argmax(s))] if model_ready else None,"uncalibrated_scores":dict(zip(labels,map(float,s))) if model_ready else {},"experimental_raw_outputs":{"TSH":float(h[0]) if model_ready else None,"FT4":float(h[1]) if model_ready else None,"T4":None},"units":{"TSH":"uIU/mL (unverified convention)","FT4":"ng/dL (unverified convention)","T4":"unavailable"},"participant_facing_status":"Inconclusive: model validation not met","validation":{"classification_accuracy":0.4576271186440678,"balanced_accuracy":0.41480481831359023,"majority_baseline":0.4576271186440678,"TSH_log10_R2":-16.40328085928351,"FT4_log10_R2":-0.12461983733715476,"T4":"not fitted"}}
pattern=hormone_pattern(report["experimental_raw_outputs"]["TSH"],report["experimental_raw_outputs"]["FT4"],report["highest_scoring_research_class"])
report["predicted_hormone_pattern"]=pattern
st.subheader("Experimental results")
st.write("**Inference status:** "+inference_status)
if model_ready:
    st.info("Highest-scoring class: "+report["highest_scoring_research_class"]+" · not a patient classification")
else:
    st.info("Acquisition complete. Open Model explorer below to see the reason and run or retry eligible research analysis without new measurements.")
st.caption("Participant-facing result: Inconclusive. Raw outputs below are for investigator demonstration only.")
for c,k,v in zip(st.columns(3),["TSH","FT4","T4"],[report["experimental_raw_outputs"][k] for k in ["TSH","FT4","T4"]]):
    c.metric(k,("Not fitted" if k=="T4" else "Not evaluated") if v is None else f"{v:.5g}")
    c.caption(report["units"][k]+" · unvalidated")
st.subheader("Predicted hormone reference-range pattern")
st.caption("Illustrative research rules applied to unvalidated estimates, assuming TSH in uIU/mL and FT4 in ng/dL. Units have not been verified; not a blood-test interpretation or diagnosis.")
st.write("**Hormone-based pattern:** "+pattern["label"])
st.caption(pattern["detail"])
st.write("**Reference intervals:** TSH 0.4–4.8 uIU/mL · FT4 0.8–1.9 ng/dL")
if "tsh_range" in pattern:
    st.write("TSH: "+pattern["tsh_range"]+" · FT4: "+pattern["ft4_range"])
st.caption("Illustrative adult intervals from MedlinePlus; laboratory, age and pregnancy-specific ranges can differ. [TSH reference](https://medlineplus.gov/ency/article/003684.htm) · [FT4 reference](https://medlineplus.gov/ency/article/003517.htm)")
if pattern["agreement"]=="Disagree":
    st.warning("The hormone-based pattern and signal classifier disagree. Neither is clinically validated; the overall participant-facing result remains inconclusive.")
elif pattern["agreement"]=="Agree":
    st.info("Both experimental methods give the same pattern. Agreement does not establish diagnostic validity.")
else:
    st.info("The two experimental methods are not comparable for this result.")
tabs=st.tabs(["Model explorer","Voice & acoustics","Tremor","Neck surface","Features","Validation","Export"])
with tabs[0]:
    if model_ready:
        st.bar_chart(pd.Series(s,index=labels,name="Uncalibrated class score"))
    else:
        st.info(inference_status)
        if model_error:
            st.error("Model execution error: "+model_error)
        if quality["flag"] in ("LOW_SIGNAL_REVIEW","CHECK_WAVEFORM"):
            reviewed=True
            if quality["flag"]=="LOW_SIGNAL_REVIEW":
                st.warning("Weak audio may not contain reliable speech features. Listen before choosing exploratory analysis.")
                audio_buffer=io.BytesIO()
                with wave.open(audio_buffer,"wb") as w:
                    w.setparams((1,2,16000,0,"NONE","not compressed"))
                    w.writeframes(x.astype("<i2").tobytes())
                st.audio(audio_buffer.getvalue(),format="audio/wav")
                reviewed=st.checkbox("I reviewed the audio and understand that exploratory outputs are unreliable.",key="review_"+stamp)
            if st.button("Run / retry exploratory ML analysis",type="primary",disabled=not reviewed,key="inference_"+stamp):
                with st.spinner("Executing multimodal research models…"):
                    try:
                        y,f,s,h=safe_evaluate(x,a,d)
                        st.session_state["result"]=(x,a,d,y,f,s,h,stamp,source)
                        st.session_state.pop("model_error",None)
                    except Exception as exc:
                        st.session_state["model_error"]=type(exc).__name__+": "+str(exc)[:300]
                st.rerun()
        else:
            st.warning("Repeat the voice capture: constant or excessively clipped audio cannot support inference. Raw data and the acquisition report remain exportable.")
    st.caption("These are model scores, not disease probabilities. Classifier performs no better than the majority baseline.")
with tabs[1]:
    st.line_chart(pd.DataFrame({"time (s)":np.arange(len(x))[::32]/16000,"PCM16":x[::32]}).set_index("time (s)"))
    if len(y):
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
    st.line_chart(pd.Series([r["value_mm"] for r in neck_quality["readings"]],index=[r["index"]+1 for r in neck_quality["readings"]],name="Surface distance (mm)",dtype=float))
    st.dataframe(pd.DataFrame(neck_quality["readings"]),hide_index=True)
    st.metric("Median distance",f"{np.median(d):.1f} mm")
    st.caption("External surface distance is not thyroid gland size.")
with tabs[4]:
    if f:
        df=pd.DataFrame(list(f.items()),columns=["Feature","Value"])
        search=st.text_input("Find feature")
        st.dataframe(df[df.Feature.str.contains(search,case=False,regex=False)],hide_index=True)
        st.download_button("Download feature CSV",df.to_csv(index=False),file_prefix+"_features.csv")
    else:
        st.info("Features unavailable until model analysis is executed.")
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
    rows=[["Target","Raw experimental output"],["Highest scoring class",report["highest_scoring_research_class"] or "Not evaluated"]]
    rows.extend([[k,f"{v:.5f}"] for k,v in report["uncalibrated_scores"].items()])
    for k in ["TSH","FT4","T4"]:
        v=report["experimental_raw_outputs"][k]
        rows.append([k,("Not fitted" if k=="T4" else "Not evaluated") if v is None else f"{v:.5g} (unit unverified)"])
    rows.extend([["Predicted hormone pattern",pattern["label"]],["Pattern detail",pattern["detail"]],["TSH / FT4 reference status",pattern.get("tsh_range","Unavailable")+" / "+pattern.get("ft4_range","Unavailable")],["Agreement with classifier",pattern["agreement"]]])
    table=Table([[p(v) for v in row] for row in rows],colWidths=[165,310]);table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#DCEFEA")),("VALIGN",(0,0),(-1,-1),"TOP"),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F3F6F7")])]))
    SimpleDocTemplate(out,pagesize=A4).build([p("ThyroTrack 6 | Investigator report","Title"),p(source.upper(),"Heading2"),p(stamp),p("Research only: not a diagnosis or measured laboratory value."),p("Inference status: "+inference_status),p(f"Voice quality: {quality['flag']}; peak {quality['peak']}; RMS {quality['rms']:.1f}; clipped {quality['clip']}. Flagged audio is not validated for inference."),Spacer(1,12),p(f"64,000 voice samples · 1,000 tremor samples · {neck_quality['received']} neck readings ({neck_quality['valid']} valid); invalid readings excluded."),Spacer(1,12),table,Spacer(1,12),p("Illustrative reference intervals: TSH 0.4–4.8 uIU/mL; FT4 0.8–1.9 ng/dL (MedlinePlus). Units are unverified; laboratory-specific ranges differ. Rule output is a research pattern, not thyroid status."),p("Participant-facing status: Inconclusive — validation not met."),p("Internal classification accuracy 45.8%; balanced accuracy 41.5%; majority baseline 45.8%. TSH and FT4 regression failed validation. T4 not fitted. No external validation.")])
    st.download_button("Download investigator PDF",out.getvalue(),"thyrotrack_"+file_prefix+"_report.pdf",mime="application/pdf",type="primary")
    st.download_button("Download research JSON",json.dumps(report,indent=2),"thyrotrack_"+file_prefix+"_report.json",mime="application/json")
    st.download_button("Download voice WAV",wav.getvalue(),file_prefix+"_voice.wav",mime="audio/wav")
    st.download_button("Download tremor CSV",pd.DataFrame(a,columns=["ax","ay","az","gx","gy","gz"]).to_csv(index_label="sample_index"),file_prefix+"_tremor.csv",mime="text/csv")
    st.download_button("Download neck CSV",pd.DataFrame(neck_quality["readings"]).to_csv(index=False),file_prefix+"_neck.csv",mime="text/csv")
