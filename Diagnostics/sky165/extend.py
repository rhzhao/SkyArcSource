from pathlib import Path
p=Path('platform/Apple/install-duo.py')
s=p.read_text().replace('import secrets\n','import secrets\nimport shutil\nimport tempfile\n')
s=s.replace('def install_update(device):\n    old=device_build(device)\n    expected=app_build(APP)','''def install_update(device, app=None):
    if app is None:
        app = APP
    old=device_build(device)
    expected=app_build(app)''').replace('app","--device",device,APP]', 'app","--device",device,app]')
pos=s.index('def build(udid=None):')
s=s[:pos]+'''def sign_native(source, work, udid, expected_sha256):
    """Sign a frozen native release in isolation using our validated Duo identity."""
    validate(APP, udid)
    info = plistlib.loads((source / "Info.plist").read_bytes())
    if (info.get("CFBundleIdentifier") != BUNDLE + ".apple"
            or info.get("CFBundleExecutable") != "SkyArcApple"
            or info.get("CFBundleSupportedPlatforms") != ["iPhoneOS"]
            or not str(info.get("CFBundleVersion", "")).isdigit()):
        raise RuntimeError("需要原生 iPhoneOS 版 SkyArc Apple.app。")
    if any(p.is_symlink() for p in source.rglob("*")):
        raise RuntimeError("原生安装包中含有符号链接。")
    dest = work / "SkyArc.app"
    shutil.copytree(source, dest)
    if hashlib.sha256((dest / "SkyArcApple").read_bytes()).hexdigest() != expected_sha256.lower():
        raise RuntimeError("原生可执行文件与本次构建的 SHA-256 不一致。")
    info["CFBundleIdentifier"] = BUNDLE
    (dest / "Info.plist").write_bytes(plistlib.dumps(info))
    entitlements = plistlib.loads(subprocess.check_output(
        ["codesign", "-d", "--entitlements", ":-", APP], stderr=subprocess.DEVNULL))
    if (not entitlements.get("application-identifier", "").endswith("." + BUNDLE)
            or not entitlements.get("get-task-allow")):
        raise RuntimeError("现有签名与 SkyArc 的开发权限不一致。")
    ent = work / "development.plist"
    ent.write_bytes(plistlib.dumps(entitlements))
    shutil.copyfile(APP / "embedded.mobileprovision", dest / "embedded.mobileprovision")
    # Use the exact signing certificate of the validated, provisioned app.
    subprocess.run(["codesign", "-d", "--extract-certificates", APP], cwd=work,
                   stderr=subprocess.PIPE, check=True)
    cert = hashlib.sha1((work / "codesign0").read_bytes()).hexdigest()
    subprocess.run(["xattr", "-cr", dest], check=True)
    subprocess.run(["codesign", "--force", "--sign", cert, "--entitlements", ent,
                    "--generate-entitlement-der", "--timestamp=none", dest],
                   stderr=subprocess.PIPE, check=True)
    validate(dest, udid)
    if app_build(dest) != str(info["CFBundleVersion"]):
        raise RuntimeError("原生签名包构建号发生变化。")
    return dest


'''+s[pos:]
s=s.replace('    args=parser.parse_args()','''    parser.add_argument("--native-app", type=Path, help="使用已构建的原生 iPhoneOS 安装包")
    parser.add_argument("--native-sha256", help="原生可执行文件的构建哈希")
    args=parser.parse_args()
    if args.native_app is not None or args.native_sha256 is not None:
        if not (args.install_only and args.native_app
                and re.fullmatch(r"[0-9a-fA-F]{64}", args.native_sha256 or "")):
            parser.error("原生包必须同时提供 --install-only、--native-app 和 --native-sha256。")''')
s=s.replace('    if not args.verify_installed:\n','''    if args.native_app:
        with tempfile.TemporaryDirectory(dir=OUTPUT) as tmp:
            signed = sign_native(args.native_app.resolve(), Path(tmp), udid, args.native_sha256)
            if duo() != (device, udid):
                raise RuntimeError("设备发生变化，未安装。")
            print("已核对原生包、设备和开发签名，准备更新到 " + app_build(signed), flush=True)
            install_update(device, signed)
        print("已安装原生版。未启动游戏或执行真机测试。")
        return
    if not args.verify_installed:
''')
p.write_text(s)
