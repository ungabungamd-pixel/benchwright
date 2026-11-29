"""Ported from carrier-forge (cforge/blocks/buck_tps563201.py), unchanged apart from imports. Parametric 3.3 V buck (T7.1, A4b/D6d): TI TPS563201, SOT-23-6, the first hand-authored block not in CM5IO.

Source: TI TPS563201 datasheet (https://www.ti.com/lit/ds/symlink/tps563201.pdf, the URL KiCad's symbol carries).
The datasheet was not available offline. The only figures checked offline are the KiCad symbol's description
(4.5-17 V in, 0.76-7 V out, 3 A, SOT-23-6) and its pinout (1 GND, 2 SW, 3 VIN, 4 VFB, 5 EN, 6 VBST). Every other
number below comes from PLAN.md T7.1 or the usual datasheet application circuit and is marked UNVERIFIED in
`reference`, which review.md lists.

Application circuit (datasheet section "Typical Application", UNVERIFIED offline):
  VIN --+-- Cin 10 uF 0805 -- GND        VBST -- Cbst 100 nF 0402 -- SW
        +-- Ren 100 k -- EN              SW -- L 2.2 uH (Bourns SRN6045TA) -- VOUT
  VOUT -- Cout 2 x 22 uF 0805 -- GND     VOUT -- R1 -- VFB -- R2 10 k -- GND
  VOUT/GND -- J 2-pin header
  Vout = Vref * (1 + R1/R2), Vref = 0.768 V, so R1 = R2 * (vout/Vref - 1), snapped to the nearest E96 value.

Recorded choices:
- Cbst (bootstrap cap VBST-SW) is in the circuit although T7.1 omits it: the converter cannot drive its high-side
  FET without it.
- R1 is the E96 value nearest to the exact R1 (linear distance). For 3.3 V that is 33.2 k, giving 3.318 V (+0.54 %).
- The VOUT port keeps the name BUCK_3V3 for any vout_v (T7.2 binding). The chip's Vout field holds the real setpoint.
- vout_v must be below vin_v (5 V when bound to +5V). The real headroom (maximum duty cycle) is UNVERIFIED.
- The inductor stays 2.2 uH for every vout_v. The datasheet table changes L with Vout (UNVERIFIED), so outputs
  far from 3.3 V get a review warning.
"""
from __future__ import annotations

from .base import Port
from .ir import Component, Netlist

VREF_V = 0.768
R2_OHMS = 10_000.0
VOUT_RANGE_V = (1.0, 7.0)
IOUT_MAX_A = 3.0
E96 = tuple(round(10 ** (i / 96), 2) for i in range(96))
DATASHEET = "https://www.ti.com/lit/ds/symlink/tps563201.pdf"

REFERENCE = {
    "part": "TI TPS563201DDCR (SOT-23-6)",
    "datasheet": DATASHEET,
    "verified_offline": {
        "vin_range_v": "4.5-17 (KiCad symbol description)",
        "vout_range_v": "0.76-7 (KiCad symbol description)",
        "iout_max_a": "3 (KiCad symbol description)",
        "pinout": "1 GND, 2 SW, 3 VIN, 4 VFB, 5 EN, 6 VBST (KiCad symbol Regulator_Switching:TPS563201)",
    },
    "unverified": {
        "vref_v": "UNVERIFIED: 0.768 V feedback reference (PLAN T7.1; datasheet Electrical Characteristics)",
        "cin": "UNVERIFIED: 10 uF 0805 input capacitor (datasheet application circuit)",
        "cbst": "UNVERIFIED: 100 nF bootstrap capacitor VBST-SW (datasheet application circuit)",
        "inductor": "UNVERIFIED: 2.2 uH Bourns SRN6045TA; saturation current vs iout_a not checked",
        "cout": "UNVERIFIED: 2 x 22 uF 0805 output capacitors (datasheet output-filter table)",
        "en_pullup": "UNVERIFIED: EN tied to VIN through 100 k (EN abs-max vs VIN not checked)",
        "vout_headroom": "UNVERIFIED: maximum duty cycle / minimum Vin-Vout",
    },
}

# (key, kind, value, footprint, lib_id, pin_names)
_U = ("U1", "U", "TPS563201", "Package_TO_SOT_SMD:SOT-23-6", "Regulator_Switching:TPS563201",
      {"1": "GND", "2": "SW", "3": "VIN", "4": "VFB", "5": "EN", "6": "VBST"})
_C0402, _C0805 = "Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0805_2012Metric"
_R0402 = "Resistor_SMD:R_0402_1005Metric"
_PASSIVE = {"1": "", "2": ""}


def e96_snap(ohms: float) -> float:
    """Nearest E96 value (linear distance) across decades."""
    cands = [m * 10 ** d for d in range(0, 8) for m in E96]
    return min(cands, key=lambda v: (abs(v - ohms), v))


def divider(vout_v: float) -> tuple[float, float]:
    """(R1 top, R2 bottom) in ohms for `vout_v`."""
    return e96_snap(R2_OHMS * (vout_v / VREF_V - 1.0)), R2_OHMS


def fmt_ohms(ohms: float) -> str:
    """33200 -> '33.2K 1%', 10000 -> '10K 1%', 499 -> '499R 1%' (parse_ohms-compatible)."""
    if ohms >= 1e6:
        return f"{ohms / 1e6:g}M 1%"
    if ohms >= 1e3:
        return f"{ohms / 1e3:g}K 1%"
    return f"{ohms:g}R 1%"


class BuckTPS563201:
    name = "buck_3v3"
    kind = "parametric"
    ports = (Port("VIN", "power", "Power"), Port("GND", "gnd", "Power"), Port("VOUT", "power", "Power"))
    requires: tuple[str, ...] = ()
    default_bind = {"VIN": "+5V", "GND": "GND", "VOUT": "BUCK_3V3"}
    data = {"id": "buck_3v3", "kind": "parametric", "interfaces": [], "reference": REFERENCE}

    def __repr__(self) -> str:
        return "BuckTPS563201('buck_3v3')"

    @staticmethod
    def params(params: dict) -> dict:
        vout = float(params.get("vout_v", 3.3))
        iout = float(params.get("iout_a", 2.0))
        vin = float(params.get("vin_v", 5.0))
        if not VOUT_RANGE_V[0] <= vout <= VOUT_RANGE_V[1]:
            raise ValueError(f"buck_3v3: vout_v {vout} outside {VOUT_RANGE_V}")
        if not 0 < iout <= IOUT_MAX_A:
            raise ValueError(f"buck_3v3: iout_a {iout} outside (0, {IOUT_MAX_A}]")
        if vout >= vin:
            raise ValueError(f"buck_3v3: vout_v {vout} must be below vin_v {vin}")
        return {"vout_v": vout, "iout_a": iout, "vin_v": vin}

    def components(self, params: dict) -> list[tuple]:
        p = self.params(params)
        r1, r2 = divider(p["vout_v"])
        return [
            _U,
            ("C1", "C", "10u", _C0805, "Device:C", _PASSIVE),             # Cin
            ("C2", "C", "100n", _C0402, "Device:C", _PASSIVE),            # Cbst
            ("L1", "L", "2.2u", "Inductor_SMD:L_Bourns_SRN6045TA", "Device:L", _PASSIVE),
            ("C3", "C", "22u", _C0805, "Device:C", _PASSIVE),             # Cout
            ("C4", "C", "22u", _C0805, "Device:C", _PASSIVE),             # Cout
            ("R1", "R", fmt_ohms(r1), _R0402, "Device:R", _PASSIVE),      # FB top
            ("R2", "R", fmt_ohms(r2), _R0402, "Device:R", _PASSIVE),      # FB bottom
            ("R3", "R", "100K 1%", _R0402, "Device:R", _PASSIVE),         # EN pull-up
            ("J1", "J", "Conn_01x02", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
             "Connector_Generic:Conn_01x02", {"1": "Pin_1", "2": "Pin_2"}),
        ]

    # net (port name, or a local name) -> [(key, pad)]
    NETS = {
        "VIN": [("U1", "3"), ("C1", "1"), ("R3", "1")],
        "GND": [("U1", "1"), ("C1", "2"), ("C3", "2"), ("C4", "2"), ("R2", "2"), ("J1", "2")],
        "VOUT": [("L1", "2"), ("C3", "1"), ("C4", "1"), ("R1", "1"), ("J1", "1")],
        "SW": [("U1", "2"), ("C2", "2"), ("L1", "1")],
        "VBST": [("U1", "6"), ("C2", "1")],
        "FB": [("U1", "4"), ("R1", "2"), ("R2", "1")],
        "EN": [("U1", "5"), ("R3", "2")],
    }

    def build(self, inst: str, params: dict, bind: dict[str, str]) -> Netlist:
        names = {p.name for p in self.ports}
        if set(bind) != names:
            raise ValueError(f"{self.name}: bind {sorted(bind)} must cover exactly {sorted(names)}")
        p = self.params(params)
        r1, r2 = divider(p["vout_v"])
        netclass = {pt.name: pt.netclass for pt in self.ports}
        nl = Netlist()
        key_of = {}
        for n, (key, kind, value, fp, lib_id, pins) in enumerate(self.components(p)):
            key_of[key] = f"{kind}?#{n}"
            fields = {"Block": self.name, "Instance": inst, "SrcRef": f"{self.name}:{key}", "LibId": lib_id,
                      "Units": "1"}
            if key == "U1":
                fields.update({"Vref": f"{VREF_V:g}", "Rtop": f"{r1:g}", "Rbot": f"{r2:g}",
                               "Vout": f"{p['vout_v']:g}", "Datasheet": DATASHEET})
            nl.components[key_of[key]] = Component(f"{kind}?", fp, value, kind, fields=fields, pin_names=dict(pins))
        for net, pins in self.NETS.items():
            name = bind[net] if net in names else f"{inst}/{net}"
            for key, pad in pins:
                nl.connect(name, key_of[key], pad, netclass[net] if net in names else None)
        return nl


BLOCK = BuckTPS563201()
