#!/usr/bin/env python3
"""Tracked regression gate for the Naroth laptop coding CLI.

Run from naroth-cli/:

    cd naroth-cli
    PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py

The gate runs the full CLI test file, self-test, the frozen 55-case audit, the 36-prompt real-code probe, the 30-prompt generalization probe, the 3-prompt
bounded binding-body probe, the 3-prompt bounded conditional-body probe, the
3-prompt bounded elif-chain body probe, the 4-prompt bounded for-loop body probe,
the 4-prompt bounded single-if-guard body probe, the 4-prompt bounded while-loop body probe, the 4-prompt real
unmodified-function probe, and a plain/ANSI output check. Probes run
only in disposable copies under a temporary folder,
and the gate checks that the real checkout has the same HEAD, status, and diff
afterwards. It prints one PASS/FAIL line per check, the exact commit hash, the
test count, probe fixed/abstain/fail counts, and an overall exit code.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NAROTH_DIR = ROOT / "naroth"
CLI = ROOT / "bin" / "naroth"
AUDIT_COMMIT = "3ff97e0b50cf7df5170fd4916963bca9981d3edf"
AUDIT_PATH = "naroth/audit_laptop_cli.py"
ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
PROBE_DATA_B64 = (
    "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"
    "tA=="
)


BODY_PROBE_DATA_B64 = (
    "eJy9Vn9v2zYQ/SoH/SXPsiz5Z5MgQ5PMQYttbdAYBYrIICiLsolIlEJRibPA371HSnLixnHnbZiQUNTx8ci7e4/0kxXzlSolI/NMxHxhHVtPgaVYoQLr+CawmLgPLCewrr5NP3z+dHU2/XAqqMzU0ljzR7XMRN/0O+fVKzWvUnBVedG2uwots5CRBRNM0oT/RRXPBNEgN38MrNk6EIGwnM2G9Ahuh6d5JhVsHIp5QosCrtPsltmN1Z1ic0EL1joOBOATsRj0ACkMrmBJ3AzpR3+76IZJNZUls3XTCgSPgRBBU0YInJ5CYBGSUi4IwWRUkzcLarvdMhs268Q8YbjbfTEilK1yNlcsQviKRZhh69zz0X7u9Uzbt2YvQDQsFC6DMLTOMboCu08Wx4n1PEXlguksVUXpVi8yT3hXLVnKqlVxU2muUZd8BZWdxIsTmGdpyAXTJsglwz0BFRGak0xiiu5KJuYMHrhaAo0irmNxtTuq5kv0FvE4hk5nwRXQ7tsbgHDPIOZcRGwFw2gw8uLYdUf+uzCMQvA9bzQYBKLT6ez1Hoh2u/2TJd6/h85R3xlD27T4SSYXf3y8up6Qyy9nf06u4RRusL74p3mDubHlInQglHyxVKeXNHkmVpMozY4gWPnhjY+MB2ROhQaGYD1m4d41XjJks2imtSFu5vXfnfROnnChG2+2rjp+0+nN1qn20H7t4ZfDPMCLuEITl47kMNbWSoyRRvCcYKiVafKMddyt0+nf0Kim9j6JTu5Kmtgb4tq270DPgX7Lgao2DmylxMf/PkbfOtSbOQacl5Xd6dRaOxsV9varULI82yFCYyZoUpXScyrVCWy+QZ9BhRFjLvk9VQxu2WNtLZZZmUQQ4hIo1VKoAzRZb2enXuqxRpEjv3c07I9cdzycD73hzxW5mf+WIDcArcfxQOvRtPhp6LmdDls3x1Ao2YLOrxhuljTsSLIH1J8ed7HLpN0UulaK/Vx3g+UCyNWXz9PJxXTyG/mkFV+LUz941j2DPn49m07I75NvDazdwHQx9uBg252LJ7dUhT477cBy8Rp1t/jYwJiIKpBG5Uxfnkg/F6td93K/1/TiVdPLb9FZ4+3gS2i/nHWV/gc171JAnSmMrZbi4fN5RGRB/40HyWiEJ4NaKeOlOmC2Nd9/qfkq2XiPRlwsdkh9e7y5cosMuKr5WoB64HjRUsiTsoDwTT3/uBSq7EdTIAR7AM0DSLOIbURbadqrHtc9isdsGI8rMXcjdt8VZZI00n3tVCvWczxo+84A9YpAXe46GJviVamLbbRirj7roo6TQpSVYYJHmvkZEbrVcI1VmaIJSpnirdbbvu2qoQ6E/5Ddrwhs6L4VWcP4Ooz/nuNNfurbZbyPjQ124ICP2CNDudn6O+x81UY="
)


CONDITIONAL_PROBE_DATA_B64 = (
    "eNq9Vm1v2kgQ/isjf7Jlm5ck7SVUrtKLruqnNrrjy6mOrAXGYVWz666XhF6U/34zXpsYAuRySEHIZmdm5/15xIOXy5VdGsymWuXy1ht5D6lnsbKpN4LvqYfqLvUiSL3rv8dfvn29/jT+kihhtJ07cfnLzrU6dYf49+a9cO+lktb5qqU/mytGTzC7RYVGFPIfYaVWGZv1yl+pd/OYqlR50Tox1lBaclFqY2HtUk0LUVXw10L/QL+V9sb0uBIVBqNUAX1mmAMrsqq2q7DIWxV/+NwjN2js2CzR50eQKplDlimxwCyDJKGUs2whpMoyaoq7vA7Icj+oE67j5LJAyvZQjWSKqxKnFmdkvsKZN/ruXQ2GJL8anNTPU++mYyQmlaUwZEbSKVVX0c8HT9LF5p4V5ha5S240fffKpoXsGyy1C0o5LUo2+ixX4MSCjBbCTudYfQABfAb8uRRFBdJWUBqkBEEboAQMCe4lGdg5tpqKZjDvsW92Qq5nMs8hjm+lBdHfmwxM9utSFcfxocupCsPwsIfLS4gvLqLfIKTncACXlzQ19+WF6Jbt82FE9ZmoKao+BBB/hInWBc075oEbpGVUoLTtdKXuFy3IpqTnmsW98htNSDvUTz3ak5Cd0X49ORo1wk4UXsNGikWFOyy2Igs1ezl0pwOVyDHjC77R2kZwJ4olNl2YGhSWDlw9JPCZlgHrdlxzp1676Q16c9o9eBoVNGjmiRHcdkN7/B9gzWg4hOo/eJn9Z8vup57oTxwdCWpOBA3yX+fiaAdtDtPahWv1/0uim4P3GK3Z4WQHO1TIU9AzvBjuYIYN7ZsQxGY+T9DelG8Rw7ZygxS2lUwI5+dMCPRsCaEDJ4NFjYaqZwgDsvQdZgLqflbqSq78YB99RK7S4DBRJEnn8Byl4TY9lFvgPpYuDoTcwwlV5IggcVvZwqtM1r0KPkyXxqCyCV84hhg642qZodvkN2CI48jhGF44khJexwanXTZwA6L/fTPJsxHFDjJ4bpMjQqVBLPRSEeA1t1nxWi+0QZiLOySesPc65tEAWe9F/674BOFd4lQpvAdeLAozQxgOBu/Pzhwj9Gd411fLomg5YLcDpoBBNIBwGL2v8R/yilB+vislaGHD3Uu9Px1wmMq44pwKFKqpuudMntDqxPAxocR2oK9Rh3ByGKVru+ExYHpWfgspquMNkMQdPaPtexe8YHRBRsPBS1ZkEcH5S1YnbDU8r7f95vFfYPFE2A=="
)


ELIF_CHAIN_PROBE_DATA_B64 = (
    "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"
)


CONDITION_BOUNDARY_PROBE_DATA_B64 = (
    "eNrtl11v2jAUhv/Kka9AJDRZSy9QmdimVr3aKo2bqaksQ07AWmKnsUOhVf/7bIdkTCsMtrZTJXKR4OPX9vF7nnzwQCZMoSL96wfC"
    "Y9In50FIPJIzPZmZVsyTBHx/yjWwo7yQY6QTKWKuuRR0LEsRs2LZzZcw3tYbCYF3kPAUIZMxQhgEpycnkfB9H45inB+JMk0j0el0"
    "/jTPcAh+4AXQCb0eDIdmTIwJcEUFTpnmc2wt2n0TBXPwBBbwHoK6bY8CdVkIGBUlrqKYKnxCccFMPBLWikJmuTZeXPAFbExuLQVQ"
    "EqRIl9AE5iwtUQErELRZuWtm1ayYop11y3atDJUV8SyXhYZScG0jkUhMUhuTgZV8LadIRGKSMqVg1Kpn6Y7M6ZOpvnXMbt1aaTuo"
    "RaKlME3qHnvYdtfMgIU+vy1Z2lp33Q/bnnO1veOAwOidx21nslvWAtI4MkWBBUv5PXN7cwkbSx69htN3B04PnL40p+G/c3r8FjnN"
    "peK/cyqkhtYCziBob2ZxG64V0PvQWifS0NoE/h+tdQovRGvj/Y6wNvpneKieHGA9wPoqsPrP8GjtvT1aBb3jIpZ3v7IawNkALKvh"
    "U58B4XZOg30grde3iN5jIQ0iIEutuNmsniFUva/GZ53Oi9DZeG0fjEF7J6mlMtxN2ttdGtYZ/CXopwfQD6A/L+g1vXsReeMRXOQ4"
    "0RhTNlaacUH616s/Y9XXg4V1XZbwBcaVKHTdx+7csyLTZwrrfEv41Kz+ELlkIqOPCIp5RLyIXH0bXX75fPVhdDkQrJB65qL5Us+k"
    "OHa//Y/VJXOXpjQudlupt2wrIjePtizkZ0Kbal1V7msmv+MO1VNOt6V89n3ZWr00zc1BqWAZUgqDAUSE0szYS6kxoxrcLGjjrX1L"
    "9wNDwCAd"
)


FOR_LOOP_PROBE_DATA_B64 = (
    "eNrdV21v2kgQ/isrf6l9vDRA0vaQOIW2SdtTG6oE3ekOo9Vir8Mexkt3F5I0yn+/mV0DNoGkJFJ1OhLZeHaemd15eTzceom4NnPFaSSzRFx6be829AzXJvTaZBB6PFuEXpWE3te/+h97Z1+7/Y+djClpxk48uzFjmbXcQ+1tfp+6+zwTxtmy0m85RMkRp5c844ql4jszQmYU1eqzm9Ab3oWZV11tC+WwKTGdSWXIymAWpUxrcjGVE+4vpfU+XN4xzYN2mBH4xDwhuEC11dM8TZZL+MHnOpjhyvTVnPt4CcJMJITSjE05paTTgQ1TOmUioxRC4sArhyj3AWK3bD0lIuWw34fOCKr8esYjw2NQv+ax1x54pwcNkJ8eNO215Q0LSmykDThyaoe4FMEhNTzfegLQOdgwdckxWC4/L92NRql4uZAi4s417Gw6Q61TcU2cnAoN6Y851WM24zHRksTS6CqcM+ZKR1JxeGBZTGJxKYwmLE1JJOeZIUwTRNYcso72mYnGYD4WSUJqNdAn7OXuHZHRA4thVqvVHoSHWaVSecTG8TGpHbUOq41XpGLvB+T4GBIJ/1ggG6f3MfNtoo0KSO03MpIyXZZM6OHfOYfCzAgWC0mkIiLmmRGJ4IpYC5pcCTPeFkEXvSoBUAROUizVujMKJ0UPUHqZNMRuIRfhRzmXpyzVPBePAEs6VrOu9CwVxg+9OjZYIxjUGsOyQdR+xCBoWgNEZNYq7hJK3wl24DEGazjLbvxozFRdaHtSP7DxQdHSRvCwkVyCMfcVr2vOVDT2VegNWO37cNCt/T3EE1pL0HUVxIyZptYdRCM/j5UXXadCG5tX9F9Z+i8i198LsNA7aDRbh0evXr/5FVNUKexxDcC+KEfOSeha4oqtUG+zlEV8LFMoDss024tuP07JmTKB/ibrPiA5c9p2AG7bzqP9H+BQ5JyHKPTk25yl/lZG8bHEg6rLT/AENMRLZM8zwejIGshJfn9843nwesm9d1ddcXdzC3dHLI3mqUux4gvBr7aw9xYleFEYPgVCoiPgZ0vlUKKWqzXhLBqTlYajKRbHAg08Rt1bN7Qm3q3LG/S9Q6dE4Dt0kMIPj6qNJqnA7U2JvzeO7GszNXpVo0YalkKDH+QUg7SgsS+tWpGOnGalQxoFIdCauZlB3QdEwHsP+uNTUgSVgFN27d/bTX0k4xtI/P0FeCmkjshW5nh63+GpVDs9pjzzgfqREKhi2SXg6vgYBOQXsmMrBX7EGBRjUSk76OT3GoakSNlWvCS1p7PU/WQv2Wpj6z+BtzaDNRhCzg6CfRANhDT2g1RJE1HNDUpoPXecA7Hm9EoqSwH2ieCTJnoOJABj2xQSYEc6FhOmOKQ2kpeZ+P6fnuKOWtVGC6Y4vN+f4taH3nuIc7ExY2YgEBgRnQdNjv6BIVzjWMAiI5UuD2wJvsPj5SCGpYYSPygPNH6hf3MEdB192z0/oV/PexcntN89/3DSvyjogcOC6lnvjL7rvQf1z91PZ/TP3vn7H1B+1/38mZ51v5zs1nXuwXvJ5pok8CVyf7CaMWWWw009lVdc+UHdTaGlEWuJd3cstyUSXolQge4HIZSg+5IowaHbvaA8ayWOA4ozVCrlRNNUTLh7z/5fh6hCSe8/Q5XANtp7DTAluM3R0+GrzD7ZwvJlwZ8VhS+9L7vGsMMtnDviY7YQUm3h2tUSJP3bnNMZE0rn89aUzfJpa8Jv4G1J8EfzgqVz/hi3Fhyu+bAg3ODS0kqJQ0sryJ3NV9XXpGKvljctFcxN5/Yuf8C+nlQX2Jz2LIUCxTFoggsAaCsmgBf/wNOcKCWV/+L9HDo/gtSQ3y96Z3jmF8WhBkCDybCzKPBCLpqUxwqQrls8lSymesYjH+I1Dp7VyctgkHXnrlL2E9q56M4f4I8B9zu9iiw4wu/NAKeAW7vSJg3kwhF+a97ZIh3e/QvFgIQU"
)


SINGLE_IF_GUARD_PROBE_DATA_B64 = (
    'eNrtVm1v2zYQ/isHfbEEvzvpmrjzkCxL0WBFEsTe0MEyCNmmba6ypJJU6iDIf98dKVuSp6ZptvZTlECy7p1399zp3lmIjU4lZ7M4'
    'Woil03fufUdzpX2nD2Pf4dGt7zTAd67/Gr27urw+Hb0bRIGM9cqSkzu9iqMD+9L8NXuu7TONhLa2DPVTpiLjKWfLNJBzRtxWcuc7'
    'kwc/chq7aIiOsYh1EksNOzvRLAyUguE6/sjdLbU1wttZoLjX9yPAa84XQAymjJzi4WLLooveW2iGSz2SKXfp5vmRWABjUbDmjMFg'
    'ADXG1oGIGKtlqjt3RHY9E67xshAhx1grjoUSfJPwmeZzlNrwudMfO8NOF+nDTs/cD5xJQSiYKo3WrdghsWZ4LoXv945A7UxZB3LJ'
    'KT+2Eu1AY1qsP4xinRDrrdiApU/jNJqDikFEmi+5VLBAIeiCXsk4Xa6g1+lAQnkNUA7tcQm3QZhyFAxE2CKrgZ6t0OhcLBbQbC6F'
    'hqC95xym+xQ/ajab/xb0o3q9XiV9cgLNg58ar6Fu7icnmHj7TxU1x3BDsRaaqtmkmmDN9F3CMyoIBVGs6ZwQS/OzCz8PwHDpBx4U'
    'NevfrJkpbhsIZCAUhz8pR+dSxtKtvTeC61RpmHLo+mmv0z1ArZqXqUmOfR1Zg+ZMT+qeMgxMprBRq0ExegIgqJsew8P5pzQI3ULb'
    'uF2vAV3vicJ4YBSne67wWehVUeuGcqfcPHnFUOgqGvzfDGE5CLEPjR2OehU4sg82C0X7NhYzXgEpS2cqCYVmOlAfWSI5YVu9gSRG'
    'IoctAdQqTsM5NYTk6/iWzy3wEGBAmoB1SxX/Gr4qgsrBU8HcQ12lRAmAlRKExVed40avB3V6Hu/DsSoFrhkbfVBaetD8BXSahHyM'
    'bw0iTbao9R36u7GIoGyEPJiLaAm4gzTfaDOHiI5pw2lInGK+rHpma5ZKyRG1AzuytlRriCWB1Ap540nGWCC6GcIcIRwtuXu0myR0'
    'rakKKM1Gp8Pf2fXN+duLDy1DdDM3XkEaJ4hVwNlxGUecBochtDg2nEc7pFO0XvJwdnU5Ov8wYr+dD89uLq5HF1eX38vT+9M/huff'
    '5TRTyYOPBVop660gSUg18zXuF6xNip7zCm5FC5L9SSvE1hGJuxcsjehM/rGwsrHrO/jf+jvGxV0KEqdVZiRfC2TZ9FILdzHK0Nxx'
    'a9jIODuh5m0XSMF6zm1YzfHrPh2xXpLZMr09GNHpHocRPvvftjDMnMlxDdnKMPD+AQvky0PSxc8/myt8BVyFDpYgJ9oPxB3L+48+'
    'KGSs5+dKLwXms/1QpDSopuly6yM/Qs7YWz0HFatHcSpVPOfH3YqtU+Ia98z0yBvM03bN2B0DAWj8PAlpaCqOTR5oRDINVJnPW2vi'
    'a4unHFK+L8r0vXWzzyxtmn0mLZmjw8YR1PGebZgCZpIcJsVDu6r4/acGA0p6f4f03WrIKJKHeMqVq1rSThLfaVNNsMosiZXYuF4Z'
    '/IpGj4W9Fa2AvBr3m91JGeKqEC46ZGaMYZskDRv9DjKZPPmyHBq2yWBQeCnOHkuu21ie9eFYyPsPQP+XmhWzOReybYBifprjPMdM'
    'hMHwebtgLac82yjlM7OW/Syj9vAFtS+ofUGtzIAxefgHiJb/fA=='
)


WHILE_LOOP_PROBE_DATA_B64 = (
    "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"
    "EjuL"
)


REAL_FUNCTION_PROBE_DATA_B64 = (
    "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"
)


def _probe_data() -> dict:
    raw = zlib.decompress(base64.b64decode(PROBE_DATA_B64))
    return json.loads(raw.decode("utf-8"))


def _body_probe_data() -> dict:
    raw = zlib.decompress(base64.b64decode(BODY_PROBE_DATA_B64))
    return json.loads(raw.decode("utf-8"))


def _conditional_probe_data() -> dict:
    raw = zlib.decompress(base64.b64decode(CONDITIONAL_PROBE_DATA_B64))
    return json.loads(raw.decode("utf-8"))


def _elif_chain_probe_data() -> dict:
    raw = zlib.decompress(base64.b64decode(ELIF_CHAIN_PROBE_DATA_B64))
    return json.loads(raw.decode("utf-8"))


def _condition_boundary_probe_data() -> dict:
    raw = zlib.decompress(base64.b64decode(CONDITION_BOUNDARY_PROBE_DATA_B64))
    return json.loads(raw.decode("utf-8"))


def _for_loop_probe_data() -> dict:
    raw = zlib.decompress(base64.b64decode(FOR_LOOP_PROBE_DATA_B64))
    return json.loads(raw.decode("utf-8"))


def _single_if_guard_probe_data() -> dict:
    raw = zlib.decompress(base64.b64decode(SINGLE_IF_GUARD_PROBE_DATA_B64))
    return json.loads(raw.decode("utf-8"))


def _while_loop_probe_data() -> dict:
    raw = zlib.decompress(base64.b64decode(WHILE_LOOP_PROBE_DATA_B64))
    return json.loads(raw.decode("utf-8"))


def _real_function_probe_data() -> dict:
    raw = zlib.decompress(base64.b64decode(REAL_FUNCTION_PROBE_DATA_B64))
    return json.loads(raw.decode("utf-8"))


def _one_line(value, limit: int = 500) -> str:
    text = ANSI_RE.sub("", str(value))
    text = " | ".join(part.strip() for part in text.splitlines() if part.strip())
    text = "".join(char if char >= " " and char != "\x7f" else " " for char in text)
    return text[:limit]


def _run(argv, *, cwd, env, input_text=None, timeout=600):
    kwargs = dict(
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if input_text is not None:
        kwargs["input"] = input_text
    else:
        kwargs["stdin"] = subprocess.DEVNULL
    return subprocess.run(argv, **kwargs)


def _git(args, *, cwd, env, input_text=None, check=True):
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        env=env,
        input=input_text,
        stdin=subprocess.DEVNULL if input_text is None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            "git " + " ".join(str(arg) for arg in args) + " failed: " + _one_line(proc.stderr, 300)
        )
    return proc


def _snapshot_repo() -> tuple[str, str, str]:
    env = os.environ.copy()
    head = _git(["rev-parse", "HEAD"], cwd=ROOT, env=env).stdout.strip()
    status = _git(["status", "--porcelain=v1", "--untracked-files=all"], cwd=ROOT, env=env).stdout
    diff = subprocess.run(
        ["git", "diff", "HEAD", "--binary"],
        cwd=str(ROOT),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    ).stdout
    return head, status, hashlib.sha256(diff).hexdigest()


def _copy_tracked_worktree(dest: Path, env: dict) -> None:
    """Copy the current tracked worktree files into a disposable folder."""
    raw = _git(["ls-files", "-z"], cwd=ROOT, env=env).stdout
    dest.mkdir(parents=True, exist_ok=True)
    for rel in raw.split("\0"):
        if not rel:
            continue
        src = ROOT / rel
        target = dest / rel
        if src.is_symlink():
            target.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(os.readlink(src), target)
        elif src.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)


def _init_commit(repo: Path, env: dict, message: str) -> str:
    _git(["init", "-q"], cwd=repo, env=env)
    _git(["add", "-A"], cwd=repo, env=env)
    _git(
        [
            "-c", "user.name=Naroth Regression Gate",
            "-c", "user.email=gate@example.invalid",
            "commit", "-q", "-m", message,
        ],
        cwd=repo,
        env=env,
    )
    return _git(["rev-parse", "HEAD"], cwd=repo, env=env).stdout.strip()


def _check_full_cli_tests(env: dict) -> tuple[bool, str]:
    proc = _run(
        [sys.executable, "-B", "-m", "unittest", "-q", "tests.test_naroth_cli"],
        cwd=NAROTH_DIR,
        env=env,
        timeout=600,
    )
    output = proc.stdout + "\n" + proc.stderr
    match = re.search(r"Ran (\d+) tests? in", output)
    count = int(match.group(1)) if match else 0
    ok = proc.returncode == 0 and count > 0 and re.search(r"(?m)^OK\s*$", output) is not None
    detail = f"{count} tests"
    if not ok:
        detail += f"; exit={proc.returncode}; " + _one_line(output[-800:], 300)
    return ok, detail


def _check_self_test(env: dict) -> tuple[bool, str]:
    proc = _run([str(CLI), "self-test"], cwd=ROOT, env=env, timeout=180)
    output = proc.stdout + "\n" + proc.stderr
    ok = proc.returncode == 0 and "NAROTH SELF-TEST PASSED" in output
    detail = "NAROTH SELF-TEST PASSED" if ok else f"exit={proc.returncode}; " + _one_line(output[-600:], 300)
    return ok, detail


def _check_audit(tmp: Path, env: dict) -> tuple[bool, str]:
    copy = tmp / "audit-copy"
    _copy_tracked_worktree(copy, env)
    _init_commit(copy, env, "audit copy fixture")
    source = _git(["show", AUDIT_COMMIT + ":" + AUDIT_PATH], cwd=ROOT, env=env).stdout
    proc = _run(
        [sys.executable, "-B", "-", str(copy)],
        cwd=ROOT,
        env=env,
        input_text=source,
        timeout=600,
    )
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    match = re.search(
        r"SUMMARY:\s*(\d+) PASS \(hole still present\),\s*(\d+) FIXED \(hole closed\),\s*(\d+) ERROR",
        output,
    )
    if match:
        passed, fixed, errors = (int(value) for value in match.groups())
    else:
        passed = fixed = errors = -1
    ok = proc.returncode == 0 and (passed, fixed, errors) == (0, 55, 0)
    detail = f"pass={passed} fixed={fixed} error={errors}"
    if not ok:
        detail += f"; exit={proc.returncode}; " + _one_line(output[-800:], 300)
    return ok, detail


def _check_probe(name: str, spec: dict, tmp: Path, env: dict) -> tuple[bool, str]:
    repo = tmp / (name + "-probe-copy")
    _copy_tracked_worktree(repo, env)
    (repo / ".naroth.json").write_text(spec["fixture_config"], encoding="utf-8")
    (repo / spec["test_file"]).write_text(spec["fixture_test"], encoding="utf-8")
    base = _init_commit(repo, env, name + " probe fixture")
    results = {}
    for case in spec["cases"]:
        cid = case["id"]
        try:
            _git(["reset", "--hard", base], cwd=repo, env=env)
            shutil.rmtree(repo / ".git" / "naroth-runs", ignore_errors=True)
            applied = _git(["apply", "-"], cwd=repo, env=env, input_text=case["patch"], check=False)
            if applied.returncode != 0:
                results[cid] = ("fail", "patch apply failed: " + _one_line(applied.stderr, 200))
                continue
            (repo / case["test_file"]).write_text(case["test"], encoding="utf-8")
            _git(["add", "-A"], cwd=repo, env=env)
            _git(
                [
                    "-c", "user.name=Naroth Regression Gate",
                    "-c", "user.email=gate@example.invalid",
                    "commit", "-q", "-m", "case " + cid,
                ],
                cwd=repo,
                env=env,
            )
            proc = _run(
                [
                    str(CLI), "run", "--repo", str(repo), "--task", case["prompt"],
                    "--level", "Smart", "--allow-tests", "--plain", "--json",
                ],
                cwd=ROOT,
                env=env,
                timeout=90,
            )
            try:
                report = json.loads(proc.stdout)
            except (TypeError, ValueError):
                report = None
            if isinstance(report, dict):
                status = report.get("status")
                changed = report.get("changed_files")
                tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
                baseline = (tests.get("baseline") or {}).get("status")
                after = (tests.get("after") or {}).get("status")
            else:
                status = None
                changed = None
                baseline = after = None
            if (
                proc.returncode == 0
                and status == "passed"
                and changed == [case["target"]]
                and baseline == "failed"
                and after == "passed"
            ):
                results[cid] = ("fixed", "")
            elif status == "planner_failed" and changed == []:
                results[cid] = ("abstain", "")
            else:
                detail = f"rc={proc.returncode} status={status} changed={changed}"
                if not isinstance(report, dict):
                    detail += " stderr=" + _one_line(proc.stderr[-300:], 160)
                results[cid] = ("fail", detail)
        except Exception as exc:  # noqa: BLE001 - report as a failed probe case
            results[cid] = ("fail", type(exc).__name__ + ": " + _one_line(exc, 200))
        finally:
            shutil.rmtree(repo / ".git" / "naroth-runs", ignore_errors=True)

    counts = {
        key: sum(1 for outcome, _detail in results.values() if outcome == key)
        for key in ("fixed", "abstain", "fail")
    }
    expected_fixed = set(spec["expected_fixed"])
    expected_abstain = set(spec["expected_abstain"])
    actual_fixed = {cid for cid, (outcome, _detail) in results.items() if outcome == "fixed"}
    actual_abstain = {cid for cid, (outcome, _detail) in results.items() if outcome == "abstain"}
    unexpected = []
    for cid in spec["expected_fixed"]:
        if results[cid][0] != "fixed":
            unexpected.append(f"{cid}={results[cid][0]}")
    for cid in spec["expected_abstain"]:
        if results[cid][0] != "abstain":
            unexpected.append(f"{cid}={results[cid][0]}")
    for cid, (outcome, detail) in results.items():
        if outcome == "fail":
            unexpected.append(f"{cid}=fail({detail})")
    ok = (
        counts["fail"] == 0
        and actual_fixed == expected_fixed
        and actual_abstain == expected_abstain
    )
    summary = f"fixed={counts['fixed']} abstain={counts['abstain']} fail={counts['fail']}"
    if not ok:
        summary += "; " + _one_line("; ".join(unexpected[:8]), 500)
    return ok, summary


def _check_plain_ansi(tmp: Path, env: dict) -> tuple[bool, str]:
    repo = tmp / "plain-ansi-toy-repo"
    repo.mkdir()
    (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (repo / "test_calc.py").write_text(
        "import unittest\n"
        "from calc import add\n\n"
        "class CalcTests(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n",
        encoding="utf-8",
    )
    (repo / ".naroth.json").write_text(
        json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"]}) + "\n",
        encoding="utf-8",
    )
    _init_commit(repo, env, "plain ANSI toy fixture")
    task = "Fix add() so 2 + 3 = 5."
    plain = _run(
        [
            str(CLI), "run", "--repo", str(repo), "--task", task,
            "--level", "Smart", "--allow-tests", "--plain",
        ],
        cwd=ROOT,
        env=env,
        timeout=90,
    )
    color = _run(
        [
            str(CLI), "run", "--repo", str(repo), "--task", task,
            "--level", "Smart", "--allow-tests", "--color",
        ],
        cwd=ROOT,
        env=env,
        timeout=90,
    )
    help_proc = _run([str(CLI), "--plain", "--help"], cwd=ROOT, env=env, timeout=30)
    chat = _run(
        [str(CLI), "--plain", "--repo", str(repo)],
        cwd=ROOT,
        env=env,
        input_text="/exit\n",
        timeout=30,
    )
    plain_clean = "\x1b" not in plain.stdout and "\x1b" not in plain.stderr
    plain_passed = plain.returncode == 0 and "result: PASSED" in plain.stdout
    color_has_ansi = "\x1b[" in color.stdout
    color_plain = ANSI_RE.sub("", color.stdout)
    color_passed = (
        color.returncode == 0
        and color_has_ansi
        and "result: PASSED" in color_plain
        and "\x1b" not in color_plain
    )
    help_clean = help_proc.returncode == 0 and "\x1b" not in (help_proc.stdout + help_proc.stderr)
    chat_clean = (
        chat.returncode == 0
        and "naroth: goodbye." in chat.stdout
        and "\x1b" not in (chat.stdout + chat.stderr)
    )
    ok = plain_clean and plain_passed and color_passed and help_clean and chat_clean
    detail = (
        f"plain_rc={plain.returncode} plain_clean={plain_clean} "
        f"color_rc={color.returncode} color_ansi={color_has_ansi} "
        f"help_clean={help_clean} chat_clean={chat_clean}"
    )
    if not ok:
        detail += "; plain_err=" + _one_line(plain.stderr[-200:], 150)
        detail += "; color_err=" + _one_line(color.stderr[-200:], 150)
    return ok, detail


def _check_unchanged(before: tuple[str, str, str]) -> tuple[bool, str]:
    after = _snapshot_repo()
    ok = after == before
    if ok:
        return True, f"HEAD {after[0]}, status and diff unchanged"
    return False, (
        f"HEAD {before[0]} -> {after[0]}, "
        f"status_changed={before[1] != after[1]}, diff_changed={before[2] != after[2]}"
    )


def main() -> int:
    print("NAROTH CLI REGRESSION GATE", flush=True)
    print("commit: " + _git(["rev-parse", "HEAD"], cwd=ROOT, env=os.environ.copy()).stdout.strip(), flush=True)
    before = _snapshot_repo()
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    results = []
    with tempfile.TemporaryDirectory(prefix="naroth-cli-gate-") as temp_name:
        tmp = Path(temp_name)
        home = tmp / "home"
        home.mkdir()
        env["HOME"] = str(home)

        def record(name, callback):
            try:
                ok, detail = callback()
            except Exception as exc:  # noqa: BLE001 - one failed check must not hide others
                ok = False
                detail = type(exc).__name__ + ": " + _one_line(exc, 300)
            line = ("PASS" if ok else "FAIL") + " " + name
            if detail:
                line += ": " + _one_line(detail, 700)
            print(line, flush=True)
            results.append((name, ok))

        record("full-cli-tests", lambda: _check_full_cli_tests(env))
        record("self-test", lambda: _check_self_test(env))
        record("audit-55", lambda: _check_audit(tmp, env))
        probe_data = _probe_data()
        record("real-probe-36", lambda: _check_probe("real", probe_data["real"], tmp, env))
        record(
            "generalization-probe-30",
            lambda: _check_probe("generalization", probe_data["gen"], tmp, env),
        )
        record("body-grammar-probe-3", lambda: _check_probe("body", _body_probe_data(), tmp, env))
        record(
            "conditional-body-probe-3",
            lambda: _check_probe("conditional", _conditional_probe_data(), tmp, env),
        )
        record(
            "elif-chain-probe-3",
            lambda: _check_probe("elif-chain", _elif_chain_probe_data(), tmp, env),
        )
        record(
            "condition-boundary-probe-6",
            lambda: _check_probe("condition-boundary", _condition_boundary_probe_data(), tmp, env),
        )
        record(
            "for-loop-probe-4",
            lambda: _check_probe("for-loop", _for_loop_probe_data(), tmp, env),
        )
        record(
            "single-if-guard-probe-4",
            lambda: _check_probe("single-if-guard", _single_if_guard_probe_data(), tmp, env),
        )
        record(
            "while-loop-probe-4",
            lambda: _check_probe("while-loop", _while_loop_probe_data(), tmp, env),
        )
        record(
            "real-function-probe-4",
            lambda: _check_probe("real-function", _real_function_probe_data(), tmp, env),
        )
        record("plain-ansi", lambda: _check_plain_ansi(tmp, env))
        record("real-repo-unchanged", lambda: _check_unchanged(before))
    ok = all(item_ok for _name, item_ok in results)
    print("OVERALL: " + ("PASS" if ok else "FAIL"), flush=True)
    print("exit code: " + ("0" if ok else "1"), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
