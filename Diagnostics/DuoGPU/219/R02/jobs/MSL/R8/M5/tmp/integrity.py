exec(open('tmp/change.py').read().split("change('selection'")[0])
change("batch","    local={","""    peer=HERE/"evidence/peer"
    source=build_index.read(peer/"m1-r8-source.sha256",
        "f35dbf2d5b9dc362ba4f1464f67c976da4fb09c79271fcf24d66aefaddbd41bb")
    evidence=build_index.read(peer/"m1-r8-evidence.sha256",
        "20c05ec2988305f9205db7d4aa0624e46085400a8c03b54bf35ac64120e7f992")
    enrolled=unique((n,h) for blob in (source,evidence) for h,n in
                    (s.split("  ",1) for s in blob.decode().splitlines()))
    check(len(items)==48 and items.items()<=enrolled.items(),"input not in peer final")
    local={""")
