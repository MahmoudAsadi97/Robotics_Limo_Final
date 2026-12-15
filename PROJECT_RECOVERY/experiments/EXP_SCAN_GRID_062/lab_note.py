"""One-page local inspection note, using the installed reference model and raw logs."""
import sys
from pathlib import Path
from compare import HERE, compare
sys.path.insert(0,str(HERE.parent/'EXP_LIDAR_MOUNT_055'))
from section import cut, plt, LineCollection, PLANE, LASER_X

def draw(model, output):
    report=compare()
    runs=report['captures']
    assert sum(r['scans'] for r in runs)==305 and sum(r['rear_beyond_40cm'] for r in runs)==4
    pieces=dict(cut(model))
    ink,slate,teal,red='#132E48','#435F78','#00786C','#B32C44'
    plt.rcParams['pdf.fonttype']=42
    fig=plt.figure(figsize=(8.27,11.69),facecolor='white')
    def put(x,y,text,size=10,color=ink,bold=False):
        fig.text(x,y,text,fontsize=size,color=color,weight='bold' if bold else 'normal',va='top')
    def line(y):
        fig.add_artist(plt.Line2D([.068,.932],[y,y],transform=fig.transFigure,lw=.7,color='#C8D6E4'))
    put(.068,.953,'LM-003520    /    LAB INSPECTION REQUEST',10,teal,True)
    put(.75,.953,'15 DEC 2026',10,slate,True)
    put(.068,.913,'Check the rear LiDAR sightline',21,ink,True)
    put(.068,.863,'The robot blocked turns on all 305 stationary scans. Please inspect the opening',11)
    put(.068,.842,'directly behind the scanner, where the model shows a panel at beam height.',11)
    line(.807)
    put(.068,.785,'Where to inspect',13,ink,True)
    ax=fig.add_axes([.068,.578,.51,.168])
    ax.set_xlim(14,167)
    ax.set_ylim(84,152.4)
    ax.set_aspect('equal')
    ax.axis('off')
    for key,lines in pieces.items():
        color,weight={'geometry93':(red,3.8),'geometry985':(teal,1.35)}.get(key,('#768FA9',.7))
        ax.add_collection(LineCollection(lines,linewidths=weight,colors=color))
    x,z=LASER_X*1000,PLANE*1000
    edge=pieces['geometry93'][0,0,0]
    assert abs(x-edge-35.1)<.1
    ax.plot([edge,166],[z,z],color=ink,ls='--',lw=1)
    ax.scatter([edge,x],[z,z],c=[red,ink],s=22,zorder=4)
    for pos in [edge,x]:
        ax.plot([pos,pos],[103,z],color=ink,ls=':',lw=.8)
    ax.annotate('',xy=(edge,103),xytext=(x,103),arrowprops=dict(arrowstyle='<->',color=ink))
    ax.text((edge+x)/2,96,'35.1 mm',size=9,color=ink,weight='bold',ha='center')
    for name,color,start,end in [('Panel',red,(48,143),(edge,124)),('LiDAR',teal,(104,143),(112,125))]:
        ax.annotate(name,xy=end,xytext=start,ha='center',color=color,size=10,weight='bold',
                    bbox=dict(facecolor='white',edgecolor='none',pad=.3),arrowprops=dict(arrowstyle='->',color=color))
    ax.text(16,87,'← REAR',size=8,weight='bold',color=ink)
    ax.text(149,87,'FRONT →',size=8,weight='bold',color=ink,ha='right',
            bbox=dict(facecolor='white',edgecolor='none',pad=.3))
    put(.61,.743,'Reference side section',10,teal,True)
    for i,s in enumerate(['The nominal beam is 116 mm','above the floor. The panel is','35.1 mm behind the scanner','centre in the chassis drawing.','','Confirm the actual geometry','on this unit. The source of the','reflection remains uncertain.']):
        put(.61,.716-i*.018,s,9.1,slate)
    line(.556)
    put(.068,.535,'What the scanner recorded',13,ink,True)
    cols=[.068,.271,.46,.645,.81]
    for x,s in zip(cols,['Grid setting','Slots / scan','Rear arc¹','Front gaps²','Turn veto']):
        put(x,.489,s,9,slate,True)
    for i,r in enumerate(runs):
        top=.455-i*.034
        line(top+.012)
        for x,s in zip(cols,[['Fixed','Variable','Fixed again'][i],' or '.join(map(str,sorted(r['slots']))),
                f"{r['rear_arc_deg']:.1f}°",f"{r['front_gap_count']} / {r['scans']}",f"{r['turn_veto']} / {r['scans']}"]):
            put(x,top,s,9.3,ink)
    line(.36)
    put(.068,.345,'¹ Median angle across the rear without a return beyond 40 cm.   ² Scans with a forward gap over 5°.',8.1,slate)
    put(.068,.313,'All three runs used 10 Hz. Within 40° either side of straight back, only four readings',10)
    put(.068,.292,'exceeded 40 cm. No sweep had more than one. The nearest rear readings were 3–5.8 cm.',10)
    put(.068,.271,'All scans met the timing limit. No drive commands were issued.',10)
    line(.239)
    put(.068,.218,'Requested checks before another driving trial',12,ink,True)
    for i,s in enumerate(['Inspect for a fixed obstruction at beam height. If the housing blocks the view, assess an',
                          'approved mounting solution or additional rear sensing. Keep unseen space marked unknown.',
                          'With the robot stationary, verify a measured target behind the centre and each rear corner.',
                          'Recheck the forward gaps separately. Confirm sensor poses and command-loss stopping',
                          'before driving. This report covers scanner visibility only.']):
        put(.068,.181-i*.02,s,9.3)
    put(.068,.052,'T-mini Plus    /    19:55, 19:58 and 19:59 China time    /    EXP_SCAN_GRID_062    /    LIMO four-wheel model',7.9,teal,True)
    fig.savefig(output,format='pdf',metadata={'Title':'LM-003520 rear LiDAR inspection'})
    plt.close(fig)

if __name__=='__main__':
    draw(Path(sys.argv[1]),Path(sys.argv[2]))
