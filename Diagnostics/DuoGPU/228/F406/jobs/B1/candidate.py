"""Duo 228 B1. Extract only the accepted reflection tails in the F forward path."""

from hashlib import sha256


def transform(src: str, lib: str) -> str:
    """Transform one frozen R2 F library. All other variants pass through."""
    pins = {
        "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
        "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
    }
    if lib not in pins:
        return src
    if not isinstance(src, str) or sha256(src.encode("utf-8")).hexdigest() != pins[lib]:
        raise ValueError("B1 needs the unmodified R2 F source for " + lib)
    if "b1_" in src or src.count(" = f1_forward(") != 1 or src.count(" = f1_landscape(") != 1:
        raise ValueError("B1 namespace or forward entry mismatch")

    def once(text, anchor):
        if text.count(anchor) != 1:
            raise ValueError("B1 missing or ambiguous anchor " + repr(anchor))
        return text.index(anchor)

    def definition(header):
        start = once(src, "\n" + header + "(\n") + 1
        return src[start:src.index("\n}\n", start) + 3]

    def reroute(body, targets):
        for name in targets:
            call = " = " + name + "("
            once(body, call)
            body = body.replace(call, " = b1_" + name + "(")
        return body

    def clone(name, targets=()):
        header = "metal::float3 " + name
        body = definition(header)
        return reroute(body.replace(header + "(", "metal::float3 b1_" + name + "(", 1), targets)

    def split_tail(name, bounce, params, args):
        # Keep all rejection tests and sky sampling in the caller. Return only
        # the final float3. The original scene_ray call and mix move together.
        body = clone(name)
        resource_start = once(body, "    constant Globals& g,\n")
        resource_end = once(body, "\n) {\n")
        resources = body[resource_start:resource_end]
        bound = ", ".join(line.rstrip(",").split()[-1] for line in resources.splitlines())
        start = once(body, "    Bounce " + bounce + " = scene_ray(")
        tail = body[start:]
        if (tail.count("\n") != 3 or "\n    return metal::mix(" not in tail
                or ", " + bound + ");\n" not in tail or not tail.endswith("\n}\n")):
            raise ValueError("B1 incompatible trace tail in " + name)
        leaf = "b1_hit_" + name
        definition_text = (
            "__attribute__((noinline)) metal::float3 " + leaf + "(\n"
            "    " + params + ",\n" + resources + "\n) {\n" + tail
        )
        call = "    return " + leaf + "(" + args + ", " + bound + ");\n}\n"
        return definition_text + "\n" + body[:start] + call

    # Clones are intentional. Generic landscape, clipped views and any other
    # consumers of the shared helpers keep their original call graph.
    private = [
        split_tail("water_radiance", "_e38",
                   "metal::float3 p_21, metal::float3 r_4, float dist_4, metal::float3 _e9",
                   "p_21, r_4, dist_4, _e9"),
        split_tail("city_reflection", "_e41",
                   "metal::float3 o_3, metal::float3 ray_6, float fp_2, float dist_15, metal::float3 background",
                   "o_3, ray_6, fp_2, dist_15, background"),
        clone("facade_glass", ("city_reflection",)),
        clone("district_paving", ("water_radiance", "facade_glass")),
        clone("kovik_surface", ("facade_glass",)),
    ]
    forward = definition("inline F1Surface f1_forward")
    edited = reroute(forward, ("kovik_surface", "facade_glass", "district_paving"))
    start = once(src, forward)
    return src[:start] + "\n".join(private) + "\n" + edited + src[start + len(forward):]
