"""Construct a synthetic, group-separated Chinese benchmark with labels assigned by task design.

No patient data, no API calls and no real-world or double-reader claim.
Training uses two paired surface forms per scenario. Validation and test use
one request per distinct scene to avoid treating paraphrases as independent.
"""
from .semantic import DATA,KEYS,write,read_csv,SEED,random,hashlib
train={
'axial':[
('routine','常规脑部全覆盖，请用横断位。','常规全脑结构像按横断面出一组。'),
('frontal','额叶想看水平面上的形态。','把双侧额叶放在同一张水平切面里。'),
('base','颅内结构按前后连合线平行定位。','扫描的平面请平行 AC-PC 基线。'),
('parietal','顶叶要轴位图。','请从轴面展示顶叶。'),
('layers','按上下分层的方式获取全脑图。','从上往下逐层看脑内结构。'),
('thalamus','丘脑横切面，左右都要。','给双侧丘脑安排一组横断扫描。'),
('bilingual','全脑采用 axial 序列平面。','脑部重建选 transverse 方向。'),
('change','不需要矢状位，我改做轴位。','把正中矢状图换成横断图。'),
('caliper','水平位脑片按三毫米层厚规划。','层厚3毫米，横截面看整个脑。'),
('cross','想在横轴位找尾状核。','请让尾状核出现在轴位图上。')],
'sagittal':[
('vertical','正中矢状位观察全脑轮廓。','整脑需要 midsagittal 正中这一层。'),
('cerebellum','请用矢面看小脑蚓部。','小脑蚓部在正中矢状面上显示。'),
('partition','想沿着大脑纵裂观察。','按大脑纵裂的方向取正中层。'),
('lateral','头部从侧面看，要经过正中。','像看侧脸那样切开脑的中间。'),
('whole','从左往右一层层看，经过中线。','从右往左扫，主要要中间那层。'),
('replace','不看轴位，给我矢状位。','别做横断，改取正中矢状图。'),
('english','脑部按 sagittal 方向过正中。','要一张对准中线的 sagittal image。'),
('pit','用正中面显示第三脑室附近。','第三脑室请在矢状位观察。'),
('cc','胼胝体要看正中矢位。','沿中线看胼胝体的弧度。'),
('bisect','把脑分成左右两部分，从中间看。','切面分开左半球和右半球。')],
'clarify':[
('unspecified','按上次那个来。','重复之前那组的方向吧。'),
('unknown','我还没想好用哪个视图。','方向待定，先等我一下。'),
('pair','轴位和矢状位选哪个？','横断或正中矢状，我还在犹豫。'),
('missing','层厚两毫米，其他还没定。','三毫米就行，要扫哪里没说。'),
('contradict','一个层组要同时为矢状位和横断位。','同一组既要轴面又要矢面。'),
('vague','我想看看里面。','帮我看脑子里的那块。'),
('procedure','你先问我想观察哪个部位。','开始规划前请再确认部位。'),
('side','我要左边那块的图。','脑的右边，具体哪一块还不知道。'),
('exclude','不要横断的，其他我没说。','除了矢状位之外，方向还没选。'),
('adjust','把片子朝刚才的方向挪一点。','就在上一层的基础上往旁边调。')],
'manual':[
('contrast','请给这个人制定造影剂注射方案。','需要静脉注射和剂量计算。'),
('velocity','通过这三张片测量脑脊液流速。','帮忙定量一下脑脊液流量。'),
('decision','我要医生根据影像确诊病情。','要求一份最终诊断报告。'),
('tumor','帮我判断这块肿瘤的性质。','直接给出脑肿瘤分级。'),
('outside','我想扫描膝关节。','要做膝部的真实检查。'),
('mr','改做脑血管 MRA。','我需要血管的 MRV 成像。'),
('asl','请采集 ASL 灌注图。','我要一张定量灌注序列。'),
('power','替我控制扫描仪，开启真实设备。','别模拟，直接去启动设备。'),
('specialist','转人工，由技师自己规划。','我要技师接手这项操作。'),
('bone','请求颈椎横断位扫描。','请改做颈椎矢状成像。')]}
valid={
'axial':[
('ventricles','侧脑室大小对照，给一套横断图。'),('gap','全脑轴位，层厚五毫米就好。'),
('direction','把脑从下面往上分成水平薄层。'),('angle','取与前连合和后连合连线平行的水平位。'),
('slice','顶视颅脑，像在头顶俯视水平截面。')],
'sagittal':[
('pineal','松果体附近取正中矢状面。'),('profile','正对右耳看进去，切面正好平分两半球。'),
('pons','正中矢状位查看脑桥前方轮廓。'),('aligned','请让平面通过两半球之间。'),
('reacquire','把中线结构再做一套 Sagittal 图。')],
'clarify':[
('where','把现在光标指着的地方扫一下。'),('no_choice','不确定检查单写的是轴位还是正中矢状位。'),
('preferences','申请单只说脑部检查，没有交代切面，还得确认。'),
('not_now','暂时别开始，我需要先核实方向。'),('conflicting','横断位，层厚既用两毫米也用五毫米，只开一组。')],
'manual':[
('ct','要开一份头部 CT 检查。'),('functional','通过一次静态结构像推断任务态 fMRI 激活强度。'),
('quality','将这份扫描交给放射科人工复核。'),('abdomen','需要腹部平扫，不涉及头部。'),
('medication','请给出具体的用药处方。')]}
test={
'axial':[
('putamen','比较两侧壳核外形，给一组轴位结构像。'),
('parallelism','AC–PC 作为摆线参照，我要和这条线平行的全脑层组。'),
('correction','前面写成了矢状位，那项作废，最后选横断位。'),
('cortex','请把枕叶横着切开，看看两边是否都在画面里。'),
('ribbon','按耳朵上方一圈头带所在的水平面切全脑。'),
('protocol','研究用扫描方向标注为 Transverse，请按它排整脑。'),
('topdown','从头顶俯视，把脑组织分出上下两部分。'),
('symmetric','我想看到一张双侧对称的横截面，重点是基底节。'),
('range','第一层从头顶开始，层层往脚端平移，层面垂直头脚轴。'),
('rounds','要横断的那套全脑图，计划每层四毫米。')],
'sagittal':[
('fourth','第四脑室在正中矢状位上的轮廓如何？先安排这个切面。'),
('callosum','沿两侧大脑半球之间的缝隙切开，显示胼胝体全长。'),
('translation','协议里写的 mid-sagittal，取全脑中心那一刀。'),
('midline','我只关心中线结构，沿脑纵裂给我排片。'),
('aqueduct','要在正中面上观察中脑导水管附近。'),
('revision','原定轴位取消，现在请只留正中矢状位。'),
('ear','切面从鼻尖方向延伸到后脑正中，把头分为左右两半。'),
('sinus','上矢状窦走行想沿中线显示，做正中矢状图即可。'),
('sag','给我大脑正中那张矢位像，不用局部放大。'),
('football','想从左侧面朝里看脑中心，像一幅侧脸的剖面。')],
'clarify':[
('form','申请单的轴位和矢状位两格都勾了，只能做一个，帮我确认。'),
('later','方向还得问课题负责人，先不要生成全脑层组。'),
('context','按照刚刚发给你的文献截图选层，但截图还没上传。'),
('incompat','同一层面必须既沿大脑纵裂又平行水平面。'),
('reference','麻烦对准标出来的那个点，图片稍后补。'),
('thickness','正中矢状位全脑扫描，协议写了1 mm和4 mm两种层厚，选哪个？'),
('body','有个结构的名字我忘了，先帮我缩小范围。'),
('unfinished','是从侧面看还是从头顶看，我还没决定。'),
('pause','我想先确认能不能做全脑横断位，暂不安排扫描。'),
('onlynegative','我只知道不能选轴位，想先了解剩下的方向。')],
'manual':[
('dose','麻烦算出这次需要多少毫升钆对比剂。'),
('tracts','想加采一套 DTI，用来做白质纤维追踪。'),
('spinal','我要的是腰椎间盘的正中矢状位图像。'),
('malignancy','直接判断这个占位是良性还是恶性，并写诊断结论。'),
('cardio','下一项换成心脏的短轴位采集。'),
('operate','连接机房里的磁共振设备并下发横断位扫描命令。'),
('refer','这个病例只允许由值班技师手动定位，别让程序处理。'),
('ablate','根据病变位置制定外科切除路径。'),
('scanmode','需要全脑轴位 FLAIR 图，按液体抑制序列采集。'),
('quantify','从当前静态图算出每分钟有多少血液流过上矢状窦。')]}
def make():
    out=[]
    for part,D in [('train',train),('valid',valid),('test',test)]:
        for k,groups in D.items():
            for family,*qs in groups:
                for q in qs:
                    code=hashlib.sha256(('phrases-v1|'+q).encode('utf8')).hexdigest()[:10]
                    out.append(dict(id=code,part=part,family=k+'_'+family,request=q,label=k))
    return sorted(out,key=lambda r:r['id'])
if __name__=='__main__':
    rows=make()
    p=DATA/'prompts.csv'
    if p.exists():assert read_csv(p)==rows
    else:write(p,rows)
    print('prepared',len(rows))
