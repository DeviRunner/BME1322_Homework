"""One contact sheet featuring every successful English automatic request, with no image selection."""
from . import *
from .overlays import local
def page(H,floor,one,ref,chosen,pn,ph,score,media,windows,lines):
    t=H(2,'原图对照　 /　英文主测试完成的全部四例','在同一张定位像上比较<em>论文切面与自动推荐面</em>')
    t+='''<div class="space" style="font-size:18px;margin:10px 0 12px"><span>四例均取首次摆位。数字表示三维法向夹角，交线显示两平面经过定位像的位置。</span>
    <span class="legend"><i class="refline"></i>论文切面 <i class="autoline"></i>自动推荐面</span></div>'''
    t+='<div class="contact">'
    for k,view in [('CH',2),('TH',2),('ED',0),('TU',2)]:
        r=score(k,chosen[k]);a=media[r['run']];c=one(windows,key=r['window'])
        key=r['run']+'/'+r['window']
        assert all(x is not None for x in lines[key][view])
        text=(f"中心偏移 {r['offset_mm']:.2f} mm"if r['same_plane']else '不同方向')
        t+=f'''<div class="cCard"><div class="space cTitle"><b>{ph(k)["area"]}　<span>{ph(k)["name"]}</span></b><strong>{r["angle_deg"]:.2f}°　·　{text}</strong></div>
        <div class="ctri">
        <figure><div>{ref(r['window'])}</div><figcaption>{c['caption']} · {pn[c['plane']]}</figcaption></figure>
        <figure><div><img src="{a["previewPNG"]}" alt="自动推荐"></div><figcaption>Agent · {pn[r['plane']]} · 第 {a['preview']} 层</figcaption></figure>
        <figure><div>{local(a['scouts'][view],lines[key][view])}</div><figcaption>{('轴位','冠状位','矢状位')[view]}定位像</figcaption></figure>
        </div></div>'''
    t+='</div>'
    t+='<p class="pnote" style="margin-top:8px">中心偏移是论文图窗中心到推荐平面的垂距。各图按原比例缩放。交线延伸至定位像边缘，不代表实际视野宽度。</p>'
    return t+floor('原图裁示，CC BY 4.0　 /　海马图取首窗 2c，Tullo 取同向轴位窗　 /　详见各例来源','4 例首次摆位均提示复核')
