#!/usr/bin/env python3
"""Build, install and verify SkyArc on one paired physical iPhone Duo only."""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import os
import plistlib
import re
import runpy
import secrets
import shutil
import tempfile
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Keep signatures, device IDs and provisioning profiles out of a synced project.
OUTPUT = Path.home() / "Library/Developer/SkyArc" / ("Duo-"+hashlib.sha256(os.fsencode(ROOT)).hexdigest()[:12])
BUNDLE = "org.skyarc.flightlab"
APP = OUTPUT / "xcode/Build/Products/Release-iphoneos/SkyArc.app"


def output(*args):
    return subprocess.check_output(list(args)).decode().strip()


class WaitingForDuo(RuntimeError):
    """A paired Duo may take a moment to become reachable over Wi-Fi."""


def select_device(devices):
    candidates = []
    for item in devices:
        props = item.get("properties", {})
        hw = props.get("hardware") or item.get("hardwareProperties", {})
        state = props.get("state") or item.get("deviceProperties", {})
        # A newly paired Duo can initially have no reality, then report
        # "iPhone" as its marketing name. Verify the specific model code,
        # not an editable device name or an inferred display name.
        link = props.get("connection") or item.get("connectionProperties", {})
        direct = (hw.get("platform") == "iOS" and hw.get("deviceType") == "iPhone"
                  and hw.get("ecid") and link.get("pairingState") == "paired"
                  and link.get("transportType") in ("localNetwork", "wired"))
        if hw.get("reality") != "physical" and not (hw.get("reality") is None and direct):
            continue
        if hw.get("productType") != "iPhone19,4" or hw.get("marketingName") not in (None, "iPhone", "iPhone Duo"):
            continue
        if link.get("pairingState") not in (None, "paired") or link.get("transportType") == "sameMachine":
            continue
        if state.get("visibilityClass", item.get("visibilityClass")) in ("unavailable","hidden","simulators"):
            continue
        if hw.get("udid") and item.get("identifier"):
            candidates.append((item["identifier"], hw["udid"]))
    if not candidates:
        raise WaitingForDuo(
            "未发现已配对的 iPhone Duo。请解锁手机并连接同一 Wi-Fi。iOS 27 及以上可在 "
            "Device Hub → ＋ → Pair Nearby Device 无线配对。按提示开启开发者模式并信任此 Mac。")
    if len(candidates) != 1:
        raise RuntimeError("检测到多台 Duo，请只连接要测试的那一台。")
    return candidates[0]


def duo():
    info = output("xcrun","devicectl","list","devices","--timeout","10","--quiet","--json-output","-")
    return select_device(json.loads(info)["result"]["devices"])


def wait_for_duo(seconds):
    deadline = time.monotonic() + seconds
    while True:
        try:
            return duo()
        except WaitingForDuo as error:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise
            if seconds:
                print(str(error), flush=True)
                seconds = 0
            time.sleep(min(3, remaining))


def signing_team():
    team = os.environ.get("DEVELOPMENT_TEAM")
    if team:
        return team
    pem = output("security","find-certificate","-a","-c","Apple Development","-p")
    identities = output("security","find-identity","-v","-p","codesigning")
    teams = set()
    for cert in re.findall(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----",pem,re.S):
        description = subprocess.check_output(["openssl","x509","-noout","-subject","-nameopt",
            "multiline","-fingerprint","-sha1"],input=cert.encode()).decode()
        sha = description.rsplit("=",1)[-1].strip().replace(":","")
        unit = re.search(r"organizationalUnitName\s*=\s*(\w+)",description)
        if unit and sha and sha in identities:
            teams.add(unit[1])
    if len(teams)!=1:
        raise RuntimeError("本机未找到唯一可用的 Apple Development 团队，请在 Xcode 指定签名团队或设置 DEVELOPMENT_TEAM。")
    return teams.pop()


def fingerprint():
    digest = hashlib.sha256()
    for item in [ROOT / "Cargo.toml",ROOT / "Cargo.lock", ROOT / "crates",ROOT / "graphics",
                 ROOT / "apps", ROOT / "fixtures", ROOT / "vendor", HERE / "FlightLab",
                 HERE / "SkyArc.xcodeproj/project.pbxproj",HERE / "compile-engine.sh"]:
        for p in (sorted(item.rglob("*")) if item.is_dir() else [item]):
            if p.is_file() and p.suffix in (".rs",".toml",".lock",".wgsl",".mesh",".c",".h",
                ".f32",".z",".lights",".swift",".pbxproj",".sh",".u16",".rg8",".csv",".bin",".jpg",".png",".json",".txt",".mask",".rgba8",".metal",".dat",".wgslinc",".plist"):
                digest.update(str(p.relative_to(ROOT)).encode())
                digest.update(p.read_bytes())
    return digest.hexdigest()


def validate(app, udid):
    subprocess.run(["codesign","--verify","--deep","--strict",app],check=True)
    info=plistlib.loads((app/"Info.plist").read_bytes())
    if info["CFBundleIdentifier"]!=BUNDLE or "iPhoneOS" not in info["CFBundleSupportedPlatforms"]:
        raise RuntimeError("目标包与 SkyArc iOS 不符。")
    profile=plistlib.loads(subprocess.check_output(["security","cms","-D","-i",app/"embedded.mobileprovision"]))
    if not profile["Entitlements"].get("get-task-allow"):
        raise RuntimeError("需要开发签名。")
    if profile["ExpirationDate"] <= datetime.datetime.utcnow()+datetime.timedelta(minutes=15):
        raise RuntimeError("开发签名已过期。")
    if udid and udid not in profile.get("ProvisionedDevices", []):
        raise RuntimeError("当前描述文件还没有包括这台 Duo。")


def app_build(app):
    info=plistlib.loads((app/"Info.plist").read_bytes())
    if info["CFBundleIdentifier"]!=BUNDLE:
        raise RuntimeError("安装包标识不符")
    return str(info["CFBundleVersion"])


def device_build(device):
    raw=output("xcrun","devicectl","device","info","apps","--device",device,
               "--bundle-id",BUNDLE,"--include-default-apps","--timeout","12",
               "--quiet","--json-output","-")
    apps=json.loads(raw)["result"]["apps"]
    if apps==[]:
        return None
    if len(apps)!=1 or apps[0].get("bundleIdentifier")!=BUNDLE:
        raise RuntimeError("无法唯一核对 SkyArc 安装记录")
    # Never use the marketing version (e.g. 0.9.6) as proof of a new build.
    row=apps[0]
    for key in ("bundleVersion","CFBundleVersion","buildVersion","version"):
        value=str(row.get(key,""))
        if value.isdigit():
            return value
    raise RuntimeError("设备未返回可核验的 SkyArc 构建号")


def install_update(device, app=None):
    if app is None:
        app = APP
    old=device_build(device)
    expected=app_build(app)
    if not expected.isdigit() or (old is not None and int(expected)<=int(old)):
        raise RuntimeError(f"设备已有 {old}，待安装为 {expected}，请递增构建号后重新编译。未覆盖或卸载。")
    subprocess.run(["xcrun","devicectl","device","install","app","--device",device,app],
                   check=True,stdout=subprocess.PIPE)
    actual=None
    for attempt in range(5):
        if attempt:
            time.sleep(2)
        try:
            actual=device_build(device)
        except (subprocess.CalledProcessError,ValueError,KeyError,RuntimeError):
            continue
        if actual==expected:
            print(f"{BUNDLE} 设备端回读 {old or '未安装'} → {actual}，构建号一致。",flush=True)
            return
    raise RuntimeError(f"未能确认更新，期望构建 {expected}，设备回读 {actual or '未知'}。")


def sign_native(source, work, udid, expected_sha256):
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
    # Keep a credential-free receipt for the exact bytes handed to CoreDevice.
    if os.environ.get("SKYARC_SIGNED_DIGEST") == "1":
        print("Signed executable SHA256 " + hashlib.sha256((dest / "SkyArcApple").read_bytes()).hexdigest(), flush=True)
    return dest


def build(udid=None):
    stamp=OUTPUT/"source.sha256"
    digest=fingerprint()
    project=(HERE/"SkyArc.xcodeproj/project.pbxproj").read_text()
    builds=set(re.findall(r'CURRENT_PROJECT_VERSION\[sdk=iphone\*\]" = (\d+);',project))
    if len(builds)!=1:
        raise RuntimeError("iOS 项目构建号缺失或配置不一致。")
    version=builds.pop()
    def identity():
        return digest+" "+hashlib.sha256((APP/"SkyArc").read_bytes()).hexdigest()
    if APP.is_dir() and (APP/"SkyArc").exists() and stamp.exists() and stamp.read_text()==identity() and app_build(APP)==version:
        try:
            validate(APP,udid)
            print("已核对本地签名与构建版本。",flush=True)
            return
        except (RuntimeError,subprocess.CalledProcessError,FileNotFoundError):
            pass
    print("正在用 Xcode 为 iPhone 签名并编译。",flush=True)
    cmd=["xcodebuild","-project",HERE/"SkyArc.xcodeproj","-scheme","SkyArc","-configuration","Release",
         "-destination","id="+udid if udid else "generic/platform=iOS","-derivedDataPath",OUTPUT/"xcode",
         "-allowProvisioningUpdates","DEVELOPMENT_TEAM="+signing_team()]
    if udid:
        cmd.append("-allowProvisioningDeviceRegistration")
    for k in ("CARGO_TARGET_DIR","CARGO_HOME","RUSTUP_HOME"):
        if os.environ.get(k):
            cmd.append(k+"="+os.environ[k])
    with (OUTPUT/"build.log").open("w") as log:
        result=subprocess.run([*cmd,"build"],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError("Xcode 编译或签名失败，详见 "+str(OUTPUT/"build.log"))
    validate(APP,udid)
    if app_build(APP)!=version or fingerprint()!=digest:
        raise RuntimeError("构建期间源码发生变化或成品版本与项目不符。")
    stamp.write_text(identity())
    print("iOS 开发版已通过签名校验。",flush=True)


def launch_game(args):
    # Do not print the complete devicectl invocation (contains a device ID).
    process = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if process.returncode == 0:
        return
    log = (process.stdout or "").lower()
    if "explicitly trusted" in log or "bserrorcodedescription = security" in log:
        raise RuntimeError(
            "iOS 拒绝启动。请在「设置 → 通用 → VPN 与设备管理 → 开发者 App」"
            "核对 SkyArc 的开发者并按提示验证。若已信任，请重新核对签名和描述文件。")
    if "locked" in log:
        raise RuntimeError("请先解锁 Duo，再运行 --verify-installed。")
    raise RuntimeError("Duo 启动 SkyArc 失败。请检查无线连接及手机提示。")


def verify(device):
    flag=str(secrets.randbits(60))
    target=OUTPUT / ("test-"+flag+".txt")
    prefix=["xcrun","devicectl","device"]
    launch=prefix+["process","launch","--device",device,"--terminate-existing",BUNDLE]
    print("正在核对 121 帧飞行、仪表和操控。",flush=True)
    launch_game(launch+["--","--verify","--id",flag])
    deadline=time.monotonic()+80
    try:
        while time.monotonic()<deadline:
            time.sleep(2)
            target.unlink(missing_ok=True)
            ret=subprocess.run(prefix+["copy","from","--device",device,"--domain-type","appDataContainer",
                "--domain-identifier",BUNDLE,"--source","Documents/flight-check-"+flag+".txt",
                "--destination",target,"--timeout","10"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if ret.returncode or not target.is_file():
                continue
            log=target.read_text()
            if len(log.splitlines())<121:
                continue
            checks=runpy.run_path(str(HERE/"check-flight.py"))
            checks["audit"](log)
            (OUTPUT/"device-flight.csv").write_text(",".join(checks["columns"])+"\n"+log.replace(" ",","))
            print("Duo 真机 121 帧检查通过。",flush=True)
            return
        raise RuntimeError("已请求运行，但没有收到完整的真机日志。请检查手机上是否有待确认的开发者提示。")
    finally:
        target.unlink(missing_ok=True)
        launch_game(launch)


def main():
    global APP
    parser=argparse.ArgumentParser(description=__doc__)
    opts=parser.add_mutually_exclusive_group()
    opts.add_argument("--prepare",action="store_true")
    opts.add_argument("--check",action="store_true")
    opts.add_argument("--install-only", action="store_true", help="只更新 Duo 应用，不启动或测试")
    opts.add_argument("--verify-installed", action="store_true",
                      help="运行已安装的 SkyArc 并检查真机回放，无需重装")
    opts.add_argument("--wait", type=int, default=0, metavar="SECONDS",
                      help="等待无线配对完成后，向唯一一台 Duo 安装并测试")
    parser.add_argument("--native-app", type=Path, help="使用已构建的原生 iPhoneOS 安装包")
    parser.add_argument("--native-sha256", help="原生可执行文件的构建哈希")
    args=parser.parse_args()
    if args.native_app is not None or args.native_sha256 is not None:
        if not (args.install_only and args.native_app
                and re.fullmatch(r"[0-9a-fA-F]{64}", args.native_sha256 or "")):
            parser.error("原生包必须同时提供 --install-only、--native-app 和 --native-sha256。")
    if args.wait < 0:
        parser.error("等待秒数不能为负数。")
    # The external workspace resolves to a new absolute path. Reuse the
    # validated signing template from its pre-move path for native signing
    # only. sign_native still verifies the signature, profile and device.
    if args.native_app and not APP.exists():
        logical = Path.home() / "Documents/Me Projects/SkyArcEngine"
        if logical.resolve() == ROOT:
            old = OUTPUT.with_name("Duo-"+hashlib.sha256(os.fsencode(logical)).hexdigest()[:12])
            template = old / APP.relative_to(OUTPUT)
            if template.is_dir():
                APP = template
    OUTPUT.mkdir(parents=True,exist_ok=True)
    if args.prepare:
        build()
        return
    device,udid=wait_for_duo(args.wait)
    print("已识别 iPhone Duo 真机。",flush=True)
    if args.check:
        return
    if args.native_app:
        with tempfile.TemporaryDirectory(dir=OUTPUT) as tmp:
            signed = sign_native(args.native_app.resolve(), Path(tmp), udid, args.native_sha256)
            if duo() != (device, udid):
                raise RuntimeError("设备发生变化，未安装。")
            print("已核对原生包、设备和开发签名，准备更新到 " + app_build(signed), flush=True)
            install_update(device, signed)
        print("已安装原生版。未启动游戏或执行真机测试。")
        return
    if not args.verify_installed:
        build(udid)
        if duo()!=(device,udid):
            raise RuntimeError("设备发生变化，未安装。")
        install_update(device)
    if args.install_only:
        print("已安装。未启动游戏或执行真机测试。")
        return
    verify(device)
    print("已重新打开 SkyArc，可以触控试飞。")


if __name__=="__main__":
    try:
        main()
    except (RuntimeError,subprocess.CalledProcessError,AssertionError) as error:
        sys.exit(str(error) if not isinstance(error,AssertionError) else "真机遥测未通过检查。")
