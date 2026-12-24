"""End-to-end checks with synthetic MPF files, SQLite and a temporary journal."""

from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path
from threading import Event

from PIL import Image
import pytest

from app.core.models import Approval, Kind, Match, SafetyError, ScanSummary
from app.safety.operations import make_plan
from app.scanning.scanner import inspect
from app.services import indexing
from app.services.application import Application
from tests.mpf_fixtures import make_mpf


@pytest.fixture
def service(tmp_path: Path) -> Iterator[Application]:
    app = Application(tmp_path / "home")
    app.initialize()
    try:
        assert not app.index_warning
        yield app
    finally:
        app.close()


@pytest.fixture
def photos(tmp_path: Path) -> Path:
    root = tmp_path / "photos"
    root.mkdir()
    return root


@pytest.fixture
def copies(photos: Path) -> Path:
    data = make_mpf()
    (photos / "a.jpg").write_bytes(data)
    (photos / "c.jpg").write_bytes(data)
    return photos


def scan(service: Application, root: Path) -> ScanSummary:
    return service.scan([str(root)], None, Event())


def test_exact_mpf_pair_survives_cache_restart(service: Application, copies: Path) -> None:
    cold = scan(service, copies)
    assert cold.complete and (cold.decodes, cold.cache_hits) == (2, 0)
    assert (cold.photo_count, cold.pair_count, cold.exact_count) == (2, 1, 1)
    pair, = service.index.pairs(cold.session_id)
    assert pair.kind == Kind.EXACT
    assert {Path(pair.keep.path), Path(pair.dup.path)} == {copies / "a.jpg", copies / "c.jpg"}
    assert pair.keep.sha256 == pair.dup.sha256 == sha256((copies / "a.jpg").read_bytes()).hexdigest()
    assert pair.keep.phash and pair.keep.dhash

    service.close()
    service.initialize()
    warm = scan(service, copies)
    assert warm.complete and (warm.decodes, warm.cache_hits, warm.hash_reads) == (0, 2, 2)
    assert warm.exact_count == 1
    assert service.index.photos(warm.session_id) == service.index.photos(cold.session_id)
    assert service.index.pairs(warm.session_id) == [pair]


def test_changed_preview_is_visual_only(service: Application, photos: Path) -> None:
    original, changed = photos / "original.jpg", photos / "changed.jpg"
    original.write_bytes(make_mpf())
    changed.write_bytes(make_mpf("changed_preview"))
    assert original.stat().st_size == changed.stat().st_size
    with Image.open(original) as a, Image.open(changed) as b:
        assert a.tobytes() == b.tobytes()
        a.seek(2)
        b.seek(2)
        assert a.tobytes() != b.tobytes()

    result = scan(service, photos)
    assert result.complete and result.exact_count == 0
    pair, = service.index.pairs(result.session_id)
    assert pair.kind == Kind.VISUAL
    assert {pair.keep.sha256, pair.dup.sha256} == {
        sha256(path.read_bytes()).hexdigest() for path in (original, changed)
    }
    assert pair.keep.sha256 != pair.dup.sha256
    assert pair.keep.phash == pair.dup.phash and pair.keep.dhash == pair.dup.dhash
    assert not service.prepare_session(result.session_id, Event()).moves
    warm = scan(service, photos)
    assert warm.complete and (warm.cache_hits, warm.decodes, warm.exact_count) == (2, 0, 0)
    assert service.index.pairs(warm.session_id) == [pair]


def test_bad_mpf_between_copies_preserves_matches_but_blocks_operations(
    service: Application, copies: Path,
) -> None:
    broken = copies / "b.jpg"
    broken.write_bytes(make_mpf("bad_offset"))
    result = scan(service, copies)
    assert result.status == "incomplete" and result.error_count == 1
    first, failed, last = service.index.photos(result.session_id)
    assert [Path(p.path).name for p in (first, failed, last)] == ["a.jpg", "b.jpg", "c.jpg"]
    assert first.phash and first.dhash and last.phash and last.dhash
    assert "multiframe_review_required" in failed.decode_error
    assert not failed.phash and not failed.dhash
    pair, = service.index.pairs(result.session_id)
    assert pair.kind == Kind.EXACT and {pair.keep, pair.dup} == {first, last}

    with pytest.raises(SafetyError, match="incomplete_scan"):
        service.prepare_session(result.session_id, Event())
    with pytest.raises(SafetyError, match="incomplete_scan"):
        service.prepare([pair], Event(), session=result.session_id)
    assert not service.journal.records()
    assert (copies / "a.jpg").read_bytes() == (copies / "c.jpg").read_bytes() == make_mpf()
    assert broken.read_bytes() == make_mpf("bad_offset")
    retry = scan(service, copies)
    assert retry.status == "incomplete" and (retry.cache_hits, retry.decodes) == (2, 1)
    assert service.index.pairs(retry.session_id) == [pair]
    assert service.index.photos(retry.session_id)[1].decode_error == failed.decode_error


def test_pipeline_change_redecodes_unchanged_mpf(
    service: Application, photos: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    (photos / "photo.jpg").write_bytes(make_mpf())
    current = indexing.pipeline_version()
    with monkeypatch.context() as patch:
        patch.setattr(indexing, "pipeline_version", lambda: current + ":previous")
        previous = scan(service, photos)
        assert previous.complete and previous.decodes == 1
        assert scan(service, photos).cache_hits == 1

    refreshed = scan(service, photos)
    assert refreshed.complete and (refreshed.cache_hits, refreshed.decodes) == (0, 1)
    assert service.index.photos(refreshed.session_id) == service.index.photos(previous.session_id)
    assert scan(service, photos).cache_hits == 1


def test_failed_mpf_is_retried_without_a_file_or_pipeline_change(
    service: Application, photos: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    (photos / "photo.jpg").write_bytes(make_mpf())

    def timeout(*args: object, **kwargs: object) -> None:
        raise SafetyError("decoder_timeout")

    with monkeypatch.context() as patch:
        patch.setattr("app.scanning.inspection.decode", timeout)
        failed = scan(service, photos)
        assert failed.status == "incomplete" and failed.error_count == 1
        before, = service.index.photos(failed.session_id)
        assert before.decode_error == "decoder_timeout"

    retry = scan(service, photos)
    assert retry.complete and (retry.cache_hits, retry.decodes) == (0, 1)
    after, = service.index.photos(retry.session_id)
    assert after.snapshot == before.snapshot
    assert not after.decode_error and after.phash and after.dhash
    assert scan(service, photos).cache_hits == 1


def test_confirmed_mpf_quarantine_and_restore_preserve_all_bytes(
    service: Application, copies: Path,
) -> None:
    result = scan(service, copies)
    pair, = service.index.pairs(result.session_id)
    assert result.complete and pair.kind == Kind.EXACT
    plan = service.prepare_session(result.session_id, Event())
    move, = plan.moves
    assert plan.bulk and move.source == pair.dup.path and move.keeper == pair.keep
    source, keeper, destination = Path(move.source), Path(pair.keep.path), Path(move.destination)
    original = make_mpf()
    assert source.read_bytes() == keeper.read_bytes() == original
    assert not destination.exists()

    service.execute(plan, Approval(plan), Event())
    assert not source.exists()
    assert destination.read_bytes() == keeper.read_bytes() == original

    service.close()
    service.initialize()
    restore = service.restore_plan(Event())
    back, = restore.moves
    assert (back.source, back.destination) == (move.destination, move.source)
    service.execute(restore, Approval(restore), Event())
    assert not destination.exists()
    assert source.read_bytes() == keeper.read_bytes() == original
    assert [r["state"] for r in service.journal.records()] == ["complete", "complete"]


def test_mpf_sidecar_blocks_bulk_and_invalidates_prior_plan(service: Application, copies: Path) -> None:
    result = scan(service, copies)
    pair, = service.index.pairs(result.session_id)
    plan = service.prepare_session(result.session_id, Event())
    move, = plan.moves
    sidecar = Path(move.source).with_suffix(".xmp")
    sidecar.write_bytes(b"<xmpmeta/>")

    with pytest.raises(SafetyError, match="sidecars_changed_review_again"):
        service.execute(plan, Approval(plan), Event())
    assert not service.journal.records()
    assert not Path(move.destination).exists()
    assert Path(move.source).read_bytes() == Path(pair.keep.path).read_bytes() == make_mpf()
    assert sidecar.read_bytes() == b"<xmpmeta/>"

    refreshed = scan(service, copies)
    assert refreshed.complete and refreshed.exact_count == 1
    assert not service.prepare_session(refreshed.session_id, Event()).moves
    manual = service.prepare(service.index.pairs(refreshed.session_id), Event(), session=refreshed.session_id)
    assert manual.moves[0].xmp == (str(sidecar),)


def test_identical_mpf_bytes_do_not_bypass_raw_confirmation(service: Application, photos: Path) -> None:
    # Exercise the RAW extension guard independently of session eligibility.
    # This is a mislabeled JPEG, not a camera RAW decoding sample.
    jpeg, raw = photos / "photo.jpg", photos / "copy.dng"
    data = make_mpf()
    jpeg.write_bytes(data)
    raw.write_bytes(data)
    keep, duplicate = inspect(jpeg, photos), inspect(raw, photos)
    assert keep.sha256 == duplicate.sha256 and duplicate.is_raw
    pair = Match(Kind.EXACT, keep, duplicate)
    assert not make_plan([pair], bulk=True).moves
    plan = make_plan([pair])
    move, = plan.moves
    assert move.raw and move.source == str(raw)
    with pytest.raises(SafetyError, match="raw_confirmation_required"):
        service.execute(plan, Approval(plan), Event())
    assert not service.journal.records()
    assert not Path(move.destination).exists()
    assert raw.read_bytes() == jpeg.read_bytes() == data
