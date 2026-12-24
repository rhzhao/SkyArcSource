"""MC, static 217-fleet diagnostic adapter. Source trees and all libraries stay read-only.

Use load("H01") etc to prepare the exact old patch and B reference in memory.
The returned function takes one *217 fleet control* MSL string, returns one MSL
string, and performs no I/O. It refuses 216, 216+B, any prior variant and drift.
This does not port M03stable or SEA. Both arms must use the same 217 host.
"""
import hashlib
import re
import runpy
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parents[1]
K = Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030")
C = D / "stock/baseline"
B = D / "proof/M03stable"
SHADERS = {
    "hardware": "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "daylight": "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "clear_dusk": "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "nocturnal": "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "night": "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
}
REFERENCE = {
    "hardware": "909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a",
    "daylight": "e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a",
    "clear_dusk": "6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34",
    "nocturnal": "01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931",
    "night": "f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a",
}
KEEP = {
    "apple": "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
    "post": "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
}
PATCHES = {
    "H01": "018c1d7842bf47b9b25494cf44c966f3ce40bad931755764e2ad947f01aadd72",
    "H03": "d244a6e136c6e4c101fa587be22e5e82c86a2c7fe4e3edc15eeca8e8c2e3a074",
    "H08": "32d9d0fb3dcf0862dc64cfcb86f1827845c7d89cda5f7a9f3d344b9bfa304d53",
    "MA": "8670439977c5510cb53bb1510d62fb0a0e7198c016c33a8d6229c6778619631a",
    "MB": "bdb124cd084a2e4006e346ceede8db3fb3448e08ca1be69082c75ef5348e19cc",
}
VARIANTS = ("H01","H08","H03","MA","MA:view","MA:sky","MA:pane_sky","MA:ridge",
            "MB:sincos_swell","MB:sincos_packet","MB:const_omega","MB:fold_ak")

def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()

def need(test, why):
    if not test:
        raise ValueError(why)

def section(text, name, last=None):
    def pos(fn):
        hit = list(re.finditer(r"^(?:inline )?[\w:]+ "+re.escape(fn)+r"\(\n", text, re.M))
        need(len(hit)==1, "unique signature required: "+fn)
        return hit[0].start()
    lo = pos(name)
    end = pos(last) if last else lo
    need(lo <= end, "section order")
    return text[lo:text.index("\n}", end)+2]

def graft(base, edited, current, variant):
    """Transfer only checked deltas. Reapplying these edits to B must recreate its patch exactly."""
    edits = []
    if variant == "H01":
        edits = [("town_sun","town_sun","town_sun")]
    elif variant == "H03":
        edits = [("scene_ray","scene_ray","scene_ray")]
    elif variant == "H08":
        edits = [("sky_from","h08_indirect_sky","sky_from"),("window_sky","window_sky","window_sky")]
    elif variant.startswith("MA"):
        if "sky_from_fgcore(" in edited:
            edits.extend([("sky_from","sky_from_fgcore","sky_from"),("window_sky","window_sky","window_sky_fg")])
        if "bed_fg(" in edited:
            edits.append(("bed","bed","bed_fg"))
        edits.append(("facade_glass","facade_glass","facade_glass"))
    reconstructed, result = base, current
    for original, first, last in edits:
        old = section(base,original)
        new = section(edited,first,last)
        need(section(current,original)==old, "217 base drift: "+original)
        reconstructed = reconstructed.replace(old,new,1)
        result = result.replace(old,new,1)
    if variant in ("MA","MA:pane_sky"):
        # 217 landscape has no M03stable helpers. Replace only the callee, not its arguments.
        for fn, oldarg, newarg in (("district_paving","p_42, dir_2","p_42, dir_2"),
                                   ("landscape","p_77, paneRay","p_72, paneRay")):
            def pane(s,arg):
                body = section(s,fn)
                need(body.count("window_sky(")==1 and "window_sky("+arg+"," in body, fn+" pane drift")
                return s.replace(body,body.replace("window_sky(","window_sky_fg("),1)
            reconstructed = pane(reconstructed,oldarg)
            result = pane(result,newarg)
    if variant.startswith("MB:"):
        old = section(base,"packet","swell")
        new = section(edited,"packet","swell")
        def rename(s):
            return re.sub(r"\bs_24\b","s_23",re.sub(r"\bp_72\b","p_67",s))
        need(section(current,"packet","swell")==rename(old), "wave packet drift")
        reconstructed = reconstructed.replace(old,new,1)
        result = result.replace(rename(old),rename(new),1)
    need(reconstructed==edited and result!=current,"unexpected patch extent")
    return result

def load(variant):
    need(variant in VARIANTS, "unsupported independent experiment")
    seat,_,single = variant.partition(":")
    path = (K if seat.startswith("M") else D/"jobs") / seat / "patch.py"
    need(sha(path.read_text())==PATCHES[seat], "author patch drift")
    author = runpy.run_path(str(path))["apply"]
    reference = {}
    for name, expected in SHADERS.items():
        orig = (B/(name+".metal")).read_text()
        need(sha(orig)==REFERENCE[name], "mislabelled B program: "+name)
        # Use the authors' original strict SHA validation on B, without overrides.
        edit = author(orig,keys=[single]) if single else author(orig)
        reference[expected] = orig, edit
    def apply(src):
        fingerprint = sha(src)
        need(fingerprint in reference, "requires pristine 217 fleet control, no other shader")
        return graft(*reference[fingerprint],src,variant)
    return apply

def bundle(variant, programs):
    """Read a mapping {stem: text}; validate all seven input roles before any change."""
    manifest = {**SHADERS, **KEEP}
    need(set(programs)==set(manifest), "incomplete 217 names")
    for name, expected in manifest.items():
        need(sha(programs[name])==expected, "unexpected 217 library slot: "+name)
    if variant=="off":
        return dict(programs)
    apply = load(variant)
    out = {k:(apply(v) if k in SHADERS else v) for k,v in programs.items()}
    clear = out["daylight"].replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f")
    need(clear==out["clear_dusk"], "clear specialization changed")
    return out
