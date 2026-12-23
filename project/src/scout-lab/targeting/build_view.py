"""Package the replay into a single HTML file. No external requests are made."""
from pathlib import Path
from geometry import ROOT
from . import HERE
PROJECT=ROOT.parent
OUTPUT=PROJECT/"Atlas-MRI-target-lab.html"
def build():
    main=(HERE/"view.html").read_text(encoding="utf-8")
    text=(HERE/"intent.cjs").read_text(encoding="utf-8")
    semantics="globalThis.interpret=(()=>{\n"+text[text.index("const extra="):text.index("async function compile")]+"\nreturn interpret;})();"
    data=(HERE/"work/display/display.json").read_text(encoding="utf-8").strip()
    extra=(HERE/"work/display/validation.json").read_text(encoding="utf-8")
    assert data.endswith("}") and extra.startswith("{")
    data=(data[:-1]+',"validation":'+extra+'}').replace("<",r"\u003c")
    html=main.replace("__ANATOMY__",(PROJECT/"atlas-agent/anatomy.js").read_text(encoding="utf-8"))
    interface=(HERE/"view.js").read_text(encoding="utf-8")
    prefix,call=interface.rsplit("\nshow();",1)
    interface=prefix+"\n"+(HERE/"validation.js").read_text(encoding="utf-8")+"\nshow();"+call
    html=html.replace("__SEMANTICS__",semantics).replace("__INTERFACE__",interface)
    html=html.replace("__DATA__",data)
    assert html.count("__LIVE_KEY__")==html.count("__LIVE_SUBJECTS__")==1
    OUTPUT.write_text(html,encoding="utf-8")
    print(OUTPUT,OUTPUT.stat().st_size)
if __name__=="__main__":build()
