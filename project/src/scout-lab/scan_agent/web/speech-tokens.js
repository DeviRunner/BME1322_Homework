"use strict";
// The bundled small Mandarin lexicon knows these characters individually.
// Adapt model-specific pronunciation tokens before the general parser registers
// its phrases. This has no effect on typed questions or the atlas dictionary.
(()=>{
  const add=AtlasSpeech.setExtraPhrases;
  AtlasSpeech.setExtraPhrases=phrases=>{
    const tokens=phrases.map(p=>p.replaceAll("脑室","脑 室").replaceAll("松果体","松 果 体"));
    const structures=["松 果 体","第 三 脑 室","第 四 脑 室","下 丘脑","脑 桥","中 脑 脑 桥 交 界"];
    for(const s of structures)tokens.push("看 "+s,"观察 "+s,"我 想 看 "+s);
    tokens.push("研究 褪 黑 素","我 想 研究 褪 黑 素");
    add([...new Set(tokens)]);
  };
})();
