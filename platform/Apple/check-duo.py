#!/usr/bin/env python3
"""Offline target selection and touch math. No phone is contacted."""
from pathlib import Path
import runpy
import subprocess
import tempfile
from unittest.mock import patch
import contextlib
import io

here=Path(__file__).resolve().parent
select=runpy.run_path(str(here/"install-duo.py"))["select_device"]
def sample(product,name,reality="physical",title="iPhone Duo"):
    return dict(identifier="connection", properties={
        "hardware":dict(reality=reality, productType=product,marketingName=name,udid="sample-id"),
        "state":dict(name=title)})
duo=sample("iPhone19,4","iPhone Duo",title="Phone")
air=sample("iPhone18,4","iPhone Air")
sim=sample("iPhone19,4","iPhone Duo","simulated")
for devices in ([],[air],[sim],[sim,air],[duo,duo],[sample("iPhone19,4","iPhone Air")]):
    try:
        select(devices)
        raise AssertionError("wrong target accepted")
    except RuntimeError:
        pass
assert select([air,duo,sim])==("connection","sample-id")
print("PASS • Duo only, refuse simulators, Air, multiple matches and name lookalikes")


def exercise_wifi():
    module = runpy.run_path(str(here / "install-duo.py"))
    wait = module["wait_for_duo"]
    network = sample("iPhone19,4", "iPhone Duo")
    network["properties"]["connection"] = dict(transportType="localNetwork", pairingState="paired")
    # Xcode 27.2 reports a sparse device on discovery, then generic "iPhone".
    sparse = sample("iPhone19,4", None, None)
    sparse["properties"]["hardware"].update(platform="iOS", deviceType="iPhone", ecid=1)
    sparse["properties"]["connection"] = network["properties"]["connection"]
    assert select([sparse, sim, air]) == ("connection", "sample-id")
    generic = sample("iPhone19,4", "iPhone")
    generic["properties"]["connection"] = network["properties"]["connection"]
    assert select([generic, sim, air]) == ("connection", "sample-id")
    missing = sample("iPhone19,4", None, None)
    missing["properties"]["connection"] = network["properties"]["connection"]
    simulator = sample("iPhone19,4", "iPhone", "simulated")
    simulator["properties"]["hardware"].update(platform="iOS", deviceType="iPhone", ecid=1)
    simulator["properties"]["connection"] = network["properties"]["connection"]
    assert select([network, simulator, missing, sample("iPhone18,4","iPhone")]) == ("connection", "sample-id")
    pending = sample("iPhone19,4", "iPhone Duo")
    pending["properties"]["connection"] = dict(transportType="localNetwork", pairingState="unpaired")
    disabled = sample("iPhone19,4", "iPhone Duo")
    disabled["properties"]["state"]["visibilityClass"] = "unavailable"
    targets = iter([[air,sim], [air, pending, disabled], [air,sim,network]])
    wait.__globals__["duo"] = lambda: module["select_device"](next(targets))
    with contextlib.redirect_stdout(io.StringIO()), patch("time.sleep") as sleep:
        assert wait(30) == ("connection", "sample-id")
        assert sleep.call_count == 2
    for devices, timeout, retryable in (
        ([air, sim], 0, True), ([pending, disabled], 0, True), ([network, duo], 30, False)
    ):
        wait.__globals__["duo"] = lambda devices=devices: module["select_device"](devices)
        with patch("time.sleep") as sleep:
            try:
                wait(timeout)
            except RuntimeError as error:
                assert isinstance(error, module["WaitingForDuo"]) == retryable
            else:
                raise AssertionError("A pending or ambiguous device was accepted")
            sleep.assert_not_called()


exercise_wifi()
print("PASS • simulated discovery, pairing, timeout, ambiguity and Wi-Fi selection")
with tempfile.TemporaryDirectory() as temp:
    exe=Path(temp)/"checks"
    subprocess.run(["xcrun","swiftc",here/"FlightLab/TouchControls.swift",
                    here/"TouchChecks.swift","-o",exe],check=True)
    subprocess.run([exe],check=True)


def exercise_driver(results):
    # Reuse the simulator recording to check the bridge without a device.
    module = runpy.run_path(str(here / "install-duo.py"))
    verify = module["verify"]
    with tempfile.TemporaryDirectory() as tmp:
        verify.__globals__["OUTPUT"] = Path(tmp)
        rows = results.read_text().splitlines()[1:]

        def invoke(argv, **kwargs):
            if "copy" in argv:
                dest = Path(argv[argv.index("--destination") + 1])
                dest.write_text("\n".join(rows).replace(",", " ") + "\n")
            return subprocess.CompletedProcess(argv, 0)

        with contextlib.redirect_stdout(io.StringIO()), patch("subprocess.run", side_effect=invoke) as m, patch("time.sleep"):
            verify("mock-duo")

        calls = [c.args[0] for c in m.call_args_list]
        assert len(calls) == 3 and calls[0][-4:-1] == ["--", "--verify", "--id"]
        assert all(argv[argv.index("--device") + 1] == "mock-duo" for argv in calls)
        assert calls[-1][-1] == "org.skyarc.flightlab"
        assert "appDataContainer" in calls[1]
        assert (Path(tmp) / "device-flight.csv").read_bytes() == results.read_bytes()


# The two early recordings predate the RT switches and two-camera contract.
exercise_driver(here / "fixtures" / "duo-replay.csv")
print("PASS • mocked device launches and read-back with 121-frame simulator recording and RT toggles")


def exercise_first_launch():
    check = runpy.run_path(str(here / "install-duo.py"))["verify"]
    for reason, hint in (("BSErrorCodeDescription = Security", "VPN 与设备管理"),
                         ("Device locked", "解锁"), ("Connection failed", "连接")):
        failed = subprocess.CompletedProcess([], 1, stdout=reason)
        with contextlib.redirect_stdout(io.StringIO()), patch("subprocess.run", return_value=failed) as run:
            try:
                check("mock-duo")
                raise AssertionError("Launch failure was ignored")
            except RuntimeError as error:
                assert hint in str(error) and "mock-duo" not in str(error)
            run.assert_called_once()


exercise_first_launch()
print("PASS • trust, lock and connection errors stop before telemetry or relaunch")

def exercise_update():
    import json
    driver=runpy.run_path(str(here/"install-duo.py"))["install_update"]
    scope=driver.__globals__
    scope["app_build"]=lambda _: "110"
    def app(value):
        row=dict(bundleIdentifier=scope["BUNDLE"],bundleVersion=value,version="0.9.6")
        return json.dumps({"result":{"apps":[] if value is None else [row]}})
    for versions,success in [([None,110],True),([109,109,110],True),
                             ([109]*6,False),([110],False),([111],False),
                             ([109]+[None]*5,False),([109]+["0.9.6"]*5,False)]:
        values=iter(versions)
        scope["output"]=lambda *args: app(next(values))
        with patch("time.sleep"),patch("subprocess.run") as run,contextlib.redirect_stdout(io.StringIO()):
            try:
                driver("mock-duo")
                assert success
            except RuntimeError:
                assert not success
            assert run.call_count==int(len(versions)>1)
            if run.called:
                assert run.call_args.args[0][3:5]==["install","app"]

exercise_update()
print("PASS • fresh, replacement, stale, delayed, missing, ambiguous and downgrade readbacks")
