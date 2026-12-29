"""The stand-in's own differences in the checkout: the tunnel (it needs the real token) is a sleeping container at the same
address and name; everything else of the compose files stays."""
import sys, yaml
p = sys.argv[1] + "/compose/qd-platform.yaml"
d = yaml.safe_load(open(p))
c = d["services"]["cloudflared"]
c["image"] = "curlimages/curl:8.23.0@sha256:3fb7e13e5d179a845c97d78204f3f1064d1907037f26a3ebf91710571151fd93"
c["entrypoint"], c["command"] = ["sleep"], ["86400"]
c["healthcheck"]["test"] = ["CMD", "true"]
c.pop("depends_on")
yaml.safe_dump(d, open(p, "w"), sort_keys=False)
