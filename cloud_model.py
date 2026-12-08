"""V10 preprocessing and features, for synthetic data only in the hosted demo."""
import numpy as np
import librosa
from scipy import signal, stats
from scipy.ndimage import uniform_filter1d,binary_closing
from scipy.special import softmax
from pathlib import Path
import base64,zlib
SR=16000
HP=signal.butter(4,70/(SR/2),'high',output='sos')
LP=signal.butter(6,4000/(SR/2),'low',output='sos')
CH=['ax','ay','az','gx','gy','gz']
SPEC=['mean_raw','std','rms','skew','kurt','ptp','zcr','jerk','bp_4_12','rel_4_12','rel_low','rel_high','domfreq','sp_entropy','sp_centroid']
COLUMNS=['nk_'+k for k in ['median','mean','std','range','mad','min','max']]
COLUMNS += ['tr_'+c+'_'+s for c in CH+['amag','gmag'] for s in SPEC]
COLUMNS += [name for i in range(13) for name in [f'vd_mfcc{i}_m',f'vd_mfcc{i}_s',f'vd_dmfcc{i}_s']]
COLUMNS += ['vd_'+k for k in ['centroid_m','centroid_s','bandwidth_m','bandwidth_s','rolloff_m','rolloff_s','flat_m','flat_s']+[f'contrast{i}_m' for i in range(7)]+['zcr_m','zcr_s','shimmer','rms_cv','f0_m','f0_s','f0_med','jitter','hnr','cpp','tilt']]
COLUMNS += ['vh_'+k for k in ['dur','attack_s','decay_s','env_skew','env_kurt','flux_m','flux_s','onset_hf_ratio','F1','F2','F3','F2_minus_F1','centroid_shift']]
assert len(COLUMNS)==205

def segment(x):
    x=x-np.mean(x);p=np.abs(x).max();x=x/p*.9 if p>0 else x
    y=signal.sosfiltfilt(HP,x-np.mean(x));y=signal.sosfiltfilt(LP,y)
    _,_,Z=signal.stft(y,fs=SR,nperseg=512,noverlap=384);P=np.abs(Z)**2;E=P.sum(0)
    noise=P[:,np.argsort(E)[:max(3,int(.1*P.shape[1]))]].mean(1,keepdims=True)
    G=uniform_filter1d(np.sqrt(np.maximum(1-1.5*noise/(P+1e-12),.08**2)),3,axis=1)
    _,yd=signal.istft(Z*G,fs=SR,nperseg=512,noverlap=384);y=yd[:len(y)]
    hop=160;env=np.sqrt(uniform_filter1d(y**2,800));e=20*np.log10(env[::hop]+1e-9)
    gate=max(np.percentile(e,10)+6,np.percentile(e,98)-18)
    v=binary_closing(e>gate,structure=np.ones(int(.15*SR/hop)));runs=[];i=0
    while i<len(v):
        if v[i]:
            j=i
            while j+1<len(v) and v[j+1]:j+=1
            runs.append((i,j,(10**(e[i:j+1]/10)).sum()));i=j+1
        else:i+=1
    runs=[r for r in runs if (r[1]-r[0]+1)*hop/SR>=.25]
    if runs:
        i,j,_=max(runs,key=lambda r:r[2]);a=max(0,int(i*hop-.10*SR));b=min(len(y),int(j*hop+400+.10*SR))
        if (b-a)/SR>1.8:
            cs=np.cumsum(y[a:b]**2);w=int(1.8*SR);k=int(np.argmax(cs[w:]-cs[:-w]));a,b=a+k,a+k+w
    else:
        cs=np.cumsum(y**2);w=SR;k=int(np.argmax(cs[w:]-cs[:-w]));a,b=k,k+w
    seg=y[a:b];return seg/(np.sqrt(np.mean(seg**2))+1e-9)*.1

def spectral(x,fs,prefix,raw=False):
    mean=x.mean();x=x-mean
    f,P=signal.welch(x,fs=fs,nperseg=min(256,len(x)));tot=P.sum()+1e-12
    band=(f>=4)&(f<=12);low=(f>=.5)&(f<4);high=f>12;rng=(f>=1)&(f<=15);pn=P/tot
    values=[mean if raw else np.nan,np.std(x),np.sqrt(np.mean(x**2)),stats.skew(x),stats.kurtosis(x),np.ptp(x),np.mean(np.diff(np.sign(x))!=0),np.mean(np.abs(np.diff(x)))*fs,P[band].sum(),P[band].sum()/tot,P[low].sum()/tot,P[high].sum()/tot,f[rng][np.argmax(P[rng])] if rng.any() else np.nan,-np.sum(pn*np.log(pn+1e-12)),(f*P).sum()/tot]
    return {prefix+'_'+k:v for k,v in zip(SPEC,values)}

def voice(y):
    o={};mf=librosa.feature.mfcc(y=y,sr=SR,n_mfcc=13,n_fft=512,hop_length=160);dm=librosa.feature.delta(mf)
    for i in range(13):
        o[f'vd_mfcc{i}_m']=mf[i].mean();o[f'vd_mfcc{i}_s']=mf[i].std();o[f'vd_dmfcc{i}_s']=dm[i].std()
    for nm,fn in [('centroid',librosa.feature.spectral_centroid),('bandwidth',librosa.feature.spectral_bandwidth),('rolloff',librosa.feature.spectral_rolloff)]:
        v=fn(y=y,sr=SR,n_fft=512,hop_length=160)[0];o[f'vd_{nm}_m']=v.mean();o[f'vd_{nm}_s']=v.std()
    fl=librosa.feature.spectral_flatness(y=y,n_fft=512,hop_length=160)[0];o['vd_flat_m']=fl.mean();o['vd_flat_s']=fl.std()
    ct=librosa.feature.spectral_contrast(y=y,sr=SR,n_fft=512,hop_length=160)
    for i in range(ct.shape[0]):o[f'vd_contrast{i}_m']=ct[i].mean()
    z=librosa.feature.zero_crossing_rate(y,frame_length=512,hop_length=160)[0];o['vd_zcr_m']=z.mean();o['vd_zcr_s']=z.std()
    r=librosa.feature.rms(y=y,frame_length=512,hop_length=160)[0];o['vd_shimmer']=np.mean(np.abs(np.diff(r)))/(r.mean()+1e-9);o['vd_rms_cv']=r.std()/(r.mean()+1e-9)
    f0=librosa.yin(y,fmin=65,fmax=400,sr=SR,frame_length=1024,hop_length=160);f0=f0[(f0>66)&(f0<399)]
    o.update(dict(zip(['vd_f0_m','vd_f0_s','vd_f0_med','vd_jitter'],[f0.mean(),f0.std(),np.median(f0),np.mean(np.abs(np.diff(f0)))/f0.mean()] if len(f0)>5 else [np.nan]*4)))
    hn,cp=[],[]
    for s in range(0,max(1,len(y)-1024),512):
        fr=y[s:s+1024]
        if len(fr)<1024 or np.sqrt(np.mean(fr**2))<.05:continue
        ac=librosa.autocorrelate(fr);ac=ac/(ac[0]+1e-9);pk=ac[40:228].max();hn.append(10*np.log10(max(pk,1e-3)/max(1-pk,1e-3)))
        sp=np.log(np.abs(np.fft.rfft(fr*np.hanning(len(fr))))**2+1e-12);c=np.fft.irfft(sp);q=c[int(SR/400):int(SR/65)];k=np.argmax(q);co=np.polyfit(np.arange(len(q)),q,1);cp.append(q[k]-np.polyval(co,k))
        if len(hn)>=80:break
    o['vd_hnr']=np.median(hn) if hn else np.nan;o['vd_cpp']=np.median(cp) if cp else np.nan
    sp=np.abs(librosa.stft(y,n_fft=1024,hop_length=256))**2;ms=10*np.log10(sp.mean(1)+1e-12);fq=np.fft.rfftfreq(1024,1/SR);m=(fq>=100)&(fq<=4000);o['vd_tilt']=np.polyfit(np.log2(fq[m]),ms[m],1)[0]
    env=librosa.feature.rms(y=y,frame_length=400,hop_length=160)[0];pk=int(np.argmax(env));o.update(vh_dur=len(y)/SR,vh_attack_s=pk*.01,vh_decay_s=(len(env)-pk)*.01,vh_env_skew=stats.skew(env),vh_env_kurt=stats.kurtosis(env))
    S=np.abs(librosa.stft(y,n_fft=512,hop_length=160));fl=np.sqrt((np.diff(S,axis=1).clip(min=0)**2).sum(0));o['vh_flux_m']=fl.mean();o['vh_flux_s']=fl.std()
    a=y[:int(.12*SR)];sp=np.abs(np.fft.rfft(a*np.hanning(len(a))))**2;fq=np.fft.rfftfreq(len(a),1/SR);o['vh_onset_hf_ratio']=sp[fq>2000].sum()/(sp.sum()+1e-12)
    c=pk*160;s=y[max(0,c-960):c+960]
    try:
        roots=np.roots(librosa.lpc(s*np.hamming(len(s)),order=12));roots=roots[np.imag(roots)>=.01];fr=np.sort(np.arctan2(np.imag(roots),np.real(roots))*SR/(2*np.pi));fr=fr[(fr>200)&(fr<4000)]
    except Exception:fr=[]
    for i in range(3):o[f'vh_F{i+1}']=fr[i] if len(fr)>i else np.nan
    o['vh_F2_minus_F1']=o['vh_F2']-o['vh_F1'];h=len(y)//2;cen=lambda z:librosa.feature.spectral_centroid(y=z,sr=SR,n_fft=512,hop_length=160)[0].mean();o['vh_centroid_shift']=cen(y[h:])-cen(y[:h]) if h>600 else np.nan
    return o

def synthetic():
    rng=np.random.default_rng(42);t=np.arange(64000)/SR;env=np.exp(-((t-1.9)/.6)**2)
    x=np.clip((2200*np.sin(2*np.pi*150*t)+900*np.sin(2*np.pi*300*t)+300*np.sin(2*np.pi*750*t))*env+rng.normal(0,12,len(t)),-32767,32767).astype('<i2')
    t=np.arange(1000)/100;a=np.column_stack([(9.81 if i==2 else 0)+(.08 if i<3 else .01)*np.sin(2*np.pi*6*t+i)+rng.normal(0,.005,1000) for i in range(6)])
    d=np.array([80,81,79,80,80,81,80,79,80,81]);return x,a,d

def evaluate(x,a,d):
    y=segment(x.astype(float));f=voice(y)
    for i,c in enumerate(CH):f.update(spectral(a[:,i],100,'tr_'+c,True))
    for c,arr in [('amag',a[:,:3]),('gmag',a[:,3:])]:f.update(spectral(np.linalg.norm(arr,axis=1),100,'tr_'+c))
    f.update(nk_mean=d.mean(),nk_median=np.median(d),nk_std=d.std(),nk_min=d.min(),nk_max=d.max(),nk_range=np.ptp(d),nk_mad=np.mean(np.abs(np.diff(d))))
    v=np.array([f.get(c,np.nan) for c in COLUMNS],float)
    data=np.frombuffer(zlib.decompress(base64.b64decode((Path(__file__).parent/'model_coefficients.b64').read_text().strip())),dtype='<f4').astype(float)
    assert len(data)==1644
    w=data[:820].reshape(4,205);offset=data[820:1640].reshape(4,205);bias=data[1640:]
    z=np.where(np.isfinite(v),w*v,offset).sum(1)+bias
    scores=softmax(np.r_[0,z[:2]]);est=10**z[2:]
    return y,dict(zip(COLUMNS,v)),scores,est
