"""Independent package identity checks, after structural candidate reconstruction.
No production verdict is minted here. Trusted evaluator supplies exact package map
and synthetic/generated file bytes, never a map chosen by the candidate.
"""
import io, stat, zipfile
from continuance_judge109 import require, sha, git, blob, safe_path, Refused
from perpetuity import verify as v

def package_source(repo,parent,candidate,path):
    """Permit only explicitly known unchanged executable source; ZIP is nonexec.
    Candidate edit scope remains existing 100644 files, no mode changes allowed.
    """
    safe_path(path)
    if path!="native.py":
        return blob(repo,candidate,path)
    a=git(repo,"ls-tree","-z",parent,"--",path)
    b=git(repo,"ls-tree","-z",candidate,"--",path)
    require(a==b and b.count(b"\0")==1,"native source changed")
    meta,name=b[:-1].split(b"\t",1)
    mode,kind,object_id=meta.split(b" ")
    require(name==b"native.py" and mode in (b"100644",b"100755") and kind==b"blob","native source type")
    return git(repo,"cat-file","blob",object_id.decode("ascii"))

def verify_package(repo, identity, raw, bundle, expected_paths, generated, now):
    require(identity.get("format")=="naroth-independent-identity-v1" and
            identity.get("structural_verified") is True and
            identity.get("production_authorized") is False,"structural receipt")
    require(type(raw) is bytes and 0<len(raw)<=256*1024 and
            type(bundle) is bytes and 0<len(bundle)<=v.MAX,"package bounds")
    try:
        m=v.parse(raw)
        require(v.canon(m)==raw,"manifest canonical")
        v.validate_manifest(m,now=now)
        require(m["commit"]==identity["candidate"] and
                m["tree"]==identity["candidate_tree"],"manifest source identity")
        require(m["bundle"]["size"]==len(bundle) and
                m["bundle"]["sha256"]==sha(bundle),"bundle identity")
        require(type(expected_paths) is dict and type(generated) is dict and
                not set(expected_paths)&set(generated) and
                set(m["files"])==set(expected_paths)|set(generated),"trusted package inventory")
        for name in m["files"]:
            safe_path(name)
            require(not any(x in name.casefold() for x in ("judge","holdout","test_","approval","signer")),"protected package file")
        require(set(identity["scope"])<=set(expected_paths.values()),"candidate edits not installed")
        with zipfile.ZipFile(io.BytesIO(bundle)) as z:
            entries=z.infolist()
            require(len(entries)==len(m["files"]) and
                    {i.filename for i in entries}==set(m["files"]),"archive inventory")
            for i in entries:
                name=i.filename
                meta=m["files"][name]
                mode=(i.external_attr>>16)&0xffff
                require(not i.is_dir() and not i.flag_bits&1 and
                        stat.S_IFMT(mode) in (0,stat.S_IFREG) and
                        not mode&0o111 and i.file_size==meta["size"],"archive entry")
                if name in expected_paths:
                    expected=package_source(repo,identity["parent"],identity["candidate"],expected_paths[name])
                else:
                    expected=generated[name]
                require(type(expected) is bytes and sha(expected)==meta["sha256"] and
                        len(expected)==meta["size"],"source content binding")
                with z.open(i) as f:
                    data=f.read(meta["size"]+1)
                require(data==expected,"archive content")
        return dict(format="naroth-independent-package-v1",
                    parent=identity["parent"],commit=m["commit"],tree=m["tree"],
                    sequence=m["sequence"],scope=identity["scope"],
                    patch_sha256=identity["patch_sha256"],plan_sha256=identity["plan_sha256"],
                    manifest_sha256=sha(raw),bundle_sha256=sha(bundle),bundle_size=len(bundle),
                    package_verified=True,semantic_verified=False,fixture_only=True,
                    production_authorized=False)
    except (ValueError,KeyError,TypeError,OSError,RuntimeError,zipfile.BadZipFile) as exc:
        if isinstance(exc,Refused):raise
        raise Refused("invalid package") from exc
