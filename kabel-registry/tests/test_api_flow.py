from datetime import datetime, timedelta, timezone

from .conftest import PASSWORD

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def make_pole(client, h, code="JND-001", segment_id=None):
    r = client.post("/poles", headers=h, json={"pole_code": code, "latitude": -6.8935, "longitude": 107.6137, "segment_id": segment_id})
    assert r.status_code == 201, r.text
    return r.json()


def test_health_and_auth(client, users, auth):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/poles").status_code == 401
    assert client.post("/auth/login", data={"username": "officer@x.id", "password": "salah"}).status_code == 401
    me = client.get("/auth/me", headers=auth["officer"]).json()
    assert me["role"] == "officer"


def test_role_permissions(client, auth):
    assert client.post("/poles", headers=auth["viewer"], json={"pole_code": "A", "latitude": 0, "longitude": 0}).status_code == 403
    assert client.get("/poles", headers=auth["telkom"]).status_code == 403
    assert client.get("/dashboard/summary", headers=auth["viewer"]).status_code == 200
    assert client.post("/users", headers=auth["officer"], json={"email": "n@x.id", "name": "n", "password": PASSWORD, "role": "viewer"}).status_code == 403
    assert client.post("/users", headers=auth["admin"], json={"email": "n@x.id", "name": "n", "password": PASSWORD, "role": "viewer"}).status_code == 201


def test_duplicate_pole_code(client, auth):
    make_pole(client, auth["officer"])
    r = client.post("/poles", headers=auth["officer"], json={"pole_code": "JND-001", "latitude": 0, "longitude": 0})
    assert r.status_code == 409


def test_bundle_owner_from_ocr_and_low_confidence(client, auth, users):
    pole = make_pole(client, auth["officer"])
    ok = client.post(f"/poles/{pole['id']}/bundles", headers=auth["officer"], json={"label_text": "KABEL FO TELKOM", "ocr_confidence": 0.95}).json()
    assert ok["owner_operator_id"] == users["telkom"] and ok["owner_source"] == "ocr"
    blur = client.post(f"/poles/{pole['id']}/bundles", headers=auth["officer"], json={"label_text": "TELKOM", "ocr_confidence": 0.3}).json()
    assert blur["owner_operator_id"] is None  # label kabur: pemilik belum pasti, tidak dipakai
    manual = client.post(f"/poles/{pole['id']}/bundles", headers=auth["officer"], json={"owner_operator_id": users["biznet"]}).json()
    assert manual["owner_source"] == "manual"


def test_upload_validation(client, auth):
    pole = make_pole(client, auth["officer"])
    url = f"/poles/{pole['id']}/captures"
    bad = client.post(url, headers=auth["officer"], files={"photo": ("x.jpg", b"bukan gambar", "image/jpeg")})
    assert bad.status_code == 415
    ok = client.post(url, headers=auth["officer"], data={"lighting": "night"}, files={"photo": ("a.jpg", JPG, "image/jpeg")})
    assert ok.status_code == 201 and ok.json()["lighting"] == "night"
    photo = client.get(f"/captures/{ok.json()['id']}/photo", headers=auth["svc"])
    assert photo.status_code == 200 and photo.content == JPG
    assert client.get(f"/captures/{ok.json()['id']}/photo").status_code == 401


def test_detections_are_not_evidence(client, auth):
    pole = make_pole(client, auth["officer"])
    cap = client.post(f"/poles/{pole['id']}/captures", headers=auth["officer"], files={"photo": ("a.png", PNG, "image/png")}).json()
    r = client.post(f"/captures/{cap['id']}/detections", headers=auth["svc"], json={"model_version": "v0", "detections": [{"kind": "bundle", "confidence": 0.4}, {"kind": "label", "confidence": 0.9, "ocr_text": "TELKOM"}]})
    assert r.status_code == 201 and len(r.json()) == 2
    q = client.get("/poles/queue", headers=auth["officer"]).json()
    assert q[0]["pole_code"] == "JND-001" and q[0]["min_detection_confidence"] == 0.4
    # deteksi tidak mengubah klasifikasi
    bundle = client.post(f"/poles/{pole['id']}/bundles", headers=auth["officer"], json={"owner_operator_id": None}).json()
    assert bundle["classification"]["provisional"] == "red"


def test_full_flow_green_requires_two_sources_and_verification(client, auth, users):
    pole = make_pole(client, auth["officer"])
    b = client.post(f"/poles/{pole['id']}/bundles", headers=auth["officer"], json={"label_text": "Telkom", "ocr_confidence": 0.99}).json()
    bid = b["id"]
    assert b["classification"]["klass"] == "pending"

    # satu bukti saja -> merah (sementara)
    client.post(f"/bundles/{bid}/evidence", headers=auth["officer"], json={"type": "physical_termination", "assertion": "dead", "detail": "ujung kabel terpotong"})
    assert client.get(f"/bundles/{bid}", headers=auth["officer"]).json()["classification"]["provisional"] == "red"

    # bukti kedua yang bebas -> hijau sementara, tetapi belum human verified
    client.post(f"/bundles/{bid}/evidence", headers=auth["officer"], json={"type": "operator_declaration", "assertion": "dead", "detail": "surat operator"})
    c = client.get(f"/bundles/{bid}", headers=auth["officer"]).json()["classification"]
    assert c["provisional"] == "green" and c["klass"] == "pending" and not c["proposable_for_removal"]
    assert client.get("/reports/cut-list", headers=auth["viewer"]).json()["count"] == 0

    # verifikasi petugas -> hijau resmi dan masuk daftar potong
    v = client.post(f"/poles/{pole['id']}/verify", headers=auth["officer"], json={"notes": "dicek di lapangan"})
    assert v.status_code == 201 and v.json()["result"]["pole_class"] == "green"
    cut = client.get("/reports/cut-list", headers=auth["viewer"]).json()
    assert cut["count"] == 1 and "bukan perintah potong" in cut["disclaimer"].lower()

    # data berubah -> verifikasi batal, keluar dari daftar potong
    client.post(f"/bundles/{bid}/evidence", headers=auth["officer"], json={"type": "optical_check", "assertion": "alive"})
    assert client.get(f"/poles/{pole['id']}", headers=auth["officer"]).json()["human_verified"] is False
    assert client.get("/reports/cut-list", headers=auth["viewer"]).json()["count"] == 0


def test_operator_claim_dispute_and_portal(client, auth, users):
    pole = make_pole(client, auth["officer"])
    bid = client.post(f"/poles/{pole['id']}/bundles", headers=auth["officer"], json={}).json()["id"]  # pemilik tak diketahui

    portal = client.get("/portal/bundles", headers=auth["telkom"]).json()
    assert portal[0]["ownership"] == "unclaimed"

    claim = client.post(f"/bundles/{bid}/claims", headers=auth["telkom"], json={"declared_state": "active", "proof": "port OLT-12/3"})
    assert claim.status_code == 201
    # operator lain tidak bisa mengklaim bundel yang sudah diklaim
    assert client.post(f"/bundles/{bid}/claims", headers=auth["biznet"], json={"declared_state": "active"}).status_code == 409
    # operator lain tidak bisa menyanggah bundel yang bukan miliknya
    assert client.post(f"/bundles/{bid}/disputes", headers=auth["biznet"], json={"reason": "bukan milik mereka"}).status_code == 403
    assert client.get("/portal/bundles", headers=auth["biznet"]).json() == []

    # petugas menerima klaim -> pemilik tercatat, klasifikasi kuning
    review = client.post(f"/claims/{claim.json()['id']}/review", headers=auth["officer"], json={"accept": True})
    assert review.json()["status"] == "accepted"
    cls = client.get(f"/bundles/{bid}", headers=auth["officer"]).json()
    assert cls["owner_operator_id"] == users["telkom"] and cls["classification"]["provisional"] == "yellow"

    d = client.post(f"/bundles/{bid}/disputes", headers=auth["telkom"], json={"reason": "kabel masih melayani 20 pelanggan"})
    assert d.status_code == 201
    assert client.get("/dashboard/summary", headers=auth["viewer"]).json()["disputes_open"] == 1
    assert client.post(f"/disputes/{d.json()['id']}/resolve", headers=auth["officer"], json={"note": "dicek ulang"}).json()["status"] == "resolved"
    assert client.post(f"/disputes/{d.json()['id']}/resolve", headers=auth["officer"], json={"note": "lagi"}).status_code == 409


def test_claim_window_closed_makes_unclaimed_bundle_green_after_reverification(client, auth):
    past_end = datetime.now(timezone.utc) - timedelta(days=1)
    seg = client.post("/segments", headers=auth["officer"], json={"name": "Juanda", "claim_window_start": iso(past_end - timedelta(days=30)), "claim_window_end": iso(past_end)}).json()
    pole = make_pole(client, auth["officer"], segment_id=seg["id"])
    bid = client.post(f"/poles/{pole['id']}/bundles", headers=auth["officer"], json={}).json()["id"]
    client.post(f"/bundles/{bid}/evidence", headers=auth["officer"], json={"type": "physical_termination", "assertion": "dead"})
    client.post(f"/poles/{pole['id']}/verify", headers=auth["officer"], json={})
    c = client.get(f"/bundles/{bid}", headers=auth["officer"]).json()["classification"]
    assert c["klass"] == "green" and c["proposable_for_removal"]


def test_window_still_open_keeps_unclaimed_bundle_red(client, auth):
    future_end = datetime.now(timezone.utc) + timedelta(days=10)
    seg = client.post("/segments", headers=auth["officer"], json={"name": "Dago", "claim_window_end": iso(future_end)}).json()
    pole = make_pole(client, auth["officer"], segment_id=seg["id"])
    bid = client.post(f"/poles/{pole['id']}/bundles", headers=auth["officer"], json={}).json()["id"]
    client.post(f"/bundles/{bid}/evidence", headers=auth["officer"], json={"type": "physical_termination", "assertion": "dead"})
    client.post(f"/poles/{pole['id']}/verify", headers=auth["officer"], json={})
    assert client.get(f"/bundles/{bid}", headers=auth["officer"]).json()["classification"]["klass"] == "red"


def test_hazard_is_independent_of_classification_and_prioritised(client, auth):
    p1 = make_pole(client, auth["officer"], code="A-1")
    p2 = make_pole(client, auth["officer"], code="A-2")
    bad = client.post("/hazards", headers=auth["officer"], json={"description": "tanpa lokasi"})
    assert bad.status_code == 422
    h = client.post("/hazards", headers=auth["officer"], json={"pole_id": p2["id"], "description": "kabel menjuntai ke badan jalan", "severity": "high", "source": "lapor", "external_ref": "LPR-1"})
    assert h.status_code == 201 and h.json()["latitude"] is not None
    queue = client.get("/poles/queue", headers=auth["officer"]).json()
    assert [q["pole_code"] for q in queue][0] == "A-2" and queue[0]["has_open_hazard"]
    assert client.post(f"/hazards/{h.json()['id']}/resolve", headers=auth["officer"]).json()["status"] == "resolved"
    assert client.get("/hazards", headers=auth["viewer"]).json() == []


def test_nearby_and_geojson(client, auth):
    make_pole(client, auth["officer"], code="N-1")
    near = client.get("/poles/nearby", headers=auth["officer"], params={"lat": -6.8935, "lon": 107.6137, "radius_m": 30}).json()
    assert near and near[0]["distance_m"] < 1
    far = client.get("/poles/nearby", headers=auth["officer"], params={"lat": -6.9, "lon": 107.7, "radius_m": 30}).json()
    assert far == []
    gj = client.get("/map/poles.geojson", headers=auth["viewer"]).json()
    assert gj["type"] == "FeatureCollection" and gj["features"][0]["geometry"]["coordinates"] == [107.6137, -6.8935]
