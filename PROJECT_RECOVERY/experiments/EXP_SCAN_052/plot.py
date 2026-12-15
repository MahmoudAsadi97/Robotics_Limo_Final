"""Render measured, settled scan coverage from one local scan-check log."""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np


def data(path):
    header = summary = None
    scans = []
    for line in path.read_text().splitlines():
        pos = line.find('{"event":')
        if pos < 0:
            continue
        item = json.loads(line[pos:])
        if item['event'] == 'scanner_ownership':
            header = item
        if item['event'] == 'beam_data' and not item['startup']:
            scans.append(item)
        if item['event'] == 'steady_scan':
            summary = item
    if not (header and summary and scans and summary['scans'] == len(scans)):
        raise ValueError('Expected one complete scan-check log')
    return header, summary, scans


def render(path):
    header, summary, scans = data(path)
    config = json.loads((Path(__file__).resolve().parents[2]/'config/safety.example.json').read_text())
    first = scans[0]
    distance = np.array([s['ranges_m'] for s in scans], dtype=float)
    if any(s[k] != first[k] for s in scans for k in
           ['angle_min','angle_increment','range_min','range_max','frame_id']):
        raise ValueError('Sensor geometry changed')
    angle = np.degrees(first['angle_min']+np.arange(distance.shape[1])*first['angle_increment'])
    valid = (distance >= first['range_min']) & (distance <= first['range_max'])
    front = abs(angle) <= config['front_half_angle_deg']
    rear = abs(angle) >= 157.5
    rear_min = np.min(np.where(valid[:,rear],distance[:,rear],np.inf),axis=1)*100
    widths = np.array([s['gaps']['front'][0] for s in scans])
    t = np.array([s['stamp_ns']-first['stamp_ns'] for s in scans])*1e-9
    limit = config['max_unobserved_gap_deg']
    a = angle[front]
    step = (a[1]-a[0])/2
    navy, blue, teal, amber, grey = '#132e4c','#1955c6','#087e80','#b44c13','#526881'
    fig = plt.figure(figsize=(11.8,7.0),facecolor='white')
    fig.text(.067,.936,header['label']+'    /    STATIONARY LiDAR    /    '+path.stem.split('-limo')[0],
             color=blue,fontsize=10,weight='bold')
    fig.text(.067,.865,f'{int((widths>limit).sum())} of {len(scans)} scans exceeded the {limit:g}° forward gap limit',
             color=navy,fontsize=21,weight='bold')
    fig.text(.067,.816,f"{summary['startup_scans']} startup scans excluded. Each row below shows one settled scan. "
             "Teal means a valid return. Grey means no usable range.",color=grey,fontsize=11)
    heat = fig.add_axes([.09,.49,.86,.27])
    heat.imshow(valid[:,front],cmap=ListedColormap(['#e3eaf2',teal]),origin='lower',
                aspect='auto',interpolation='nearest',vmin=0,vmax=1,
                extent=(a[0]-step,a[-1]+step,.5,len(scans)+.5))
    heat.set_xlabel('Scanner angle in degrees    /    0° ahead, positive to the left',color=grey)
    heat.set_ylabel('Scan number',color=grey)
    heat.set_yticks([1,25,50,75,len(scans)] if len(scans)>80 else [1,len(scans)])
    axes=[fig.add_axes([left,.114,.392,.193]) for left in (.09,.559)]
    axes[0].plot(t,widths,'.-',lw=1,color=blue,ms=4)
    axes[0].axhline(limit,lw=1.35,ls='--',color=amber)
    axes[0].set_ylim(0, max(limit, max(widths))*1.12)
    axes[0].text(.03,.055,f'Limit {limit:g}°',transform=axes[0].transAxes,color=amber)
    axes[0].set_title(f'Widest gap ahead    /    median {np.median(widths):.2f}°',loc='left',color=navy,weight='bold')
    axes[0].set_ylabel('Degrees',color=grey)
    finite = rear_min[np.isfinite(rear_min)]
    span = f'{min(finite):.1f} to {max(finite):.1f} cm' if len(finite) else 'no returns'
    axes[1].plot(t,rear_min,'.-',lw=1,color=amber,ms=4)
    axes[1].set_title('Closest rear return    /    '+span,loc='left',color=navy,weight='bold')
    axes[1].set_ylabel('Centimetres',color=grey)
    axes[1].set_ylim(bottom=0)
    for ax in [heat,*axes]:
        ax.tick_params(length=0,pad=6,colors=grey)
        for spine in ax.spines.values():
            spine.set_visible(False)
        if ax is not heat:
            ax.set_xlabel('Seconds after warmup',color=grey)
            ax.set_axisbelow(True)
            ax.grid(axis='y',color='#dfe6f2')
            ax.set_xlim(0,t[-1])
    out = path.with_suffix('.png')
    with out.open('xb') as stream:
        fig.savefig(stream,format='png',dpi=115)
    plt.close(fig)
    print(out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log',type=Path)
    render(parser.parse_args().log)
