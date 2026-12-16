"""Basic netlist checks: single-pin nets and per-net summary of key rails."""
import re, sys, collections
s = re.sub(r"\s+", " ", open(sys.argv[1]).read())
s = s[s.index("(nets"):]
nets = re.findall(r'\(net \(code "?\d+"?\) \(name "([^"]*)"\)(.*?)(?=\(net \(code|$)', s)
single = []
summary = {}
for name, body in nets:
    nodes = re.findall(r'\(node \(ref "?([^")\s]+)"?\) \(pin "?([^")\s]+)"?\)', body)
    if len(nodes) == 1 and not name.startswith("unconnected"):
        single.append((name, nodes))
    summary[name] = nodes
print("nets:", len(nets))
print("single-pin nets:", len(single))
for n, nodes in single:
    print("  ", n, nodes)
for rail in ("GND", "+1V8", "+3V3", "+3V3_USB", "+0V8_CORE", "VSYS", "VBAT", "VBUS", "POR_N", "I2C_SDA", "I2C_SCL"):
    nodes = summary.get(rail, [])
    print(f"{rail}: {len(nodes)} pins, parts {sorted(set(r for r, _ in nodes))}")
