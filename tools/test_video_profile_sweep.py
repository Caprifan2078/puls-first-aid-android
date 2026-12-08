import json
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from video_profile_sweep import checked_destination, rank_sources, winner, preflight, visible_guide_topics, measured_profile_count, completed_source_keys, next_sources, load_prior_reports, sample_visual, PROFILES, ROOT
from video_compression_pilot import compress, audio_hash, audio_timing, verify_packet_timing
from test_video_compression_provenance import ROW, NAME

def result(crf=20, size=800, **changes):
    return {"status": "candidate", "crf": crf, "original_bytes": 1000, "candidate_bytes": size,
            "ssim": .99, "min_frame_ssim": .97, "clinical_approval": False,
            "visual_review": "pending", "rights_review": "pending", "candidate_sha256": "a"*64, **changes}

class SweepTests(unittest.TestCase):
    def test_select_smallest_passing_candidate(self):
        a,b,c = result(20,800),result(23,700),result(26,600,status="quality_or_savings_gate")
        self.assertEqual(winner([a,b,c]),b)
        self.assertIsNone(winner([c]))
        self.assertEqual(winner([result(23,700),result(20,700,ssim=.995)])["crf"],20)

    def test_independent_gate(self):
        for changes in ({"clinical_approval":True},{"rights_review":"approved"},{"visual_review":"approved"},
                        {"candidate_bytes":900},{"ssim":.984},{"min_frame_ssim":.949},
                        {"candidate_sha256":"bad"},{"crf":29}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    winner([{**result(),**changes}])

    def test_invalid_profiles_rejected_before_probe(self):
        for crf in (True,19,21,29,100,None):
            with self.assertRaises(ValueError):
                compress(Path("missing"),Path("missing"),crf)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg required")
    def test_audio_timing_shift_rejected_despite_identical_payload(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, shifted = root/"source.mp4", root/"shifted.mp4"
            def ffmpeg(*args):
                subprocess.run(["ffmpeg","-v","error","-nostdin",*map(str,args)],
                               check=True, capture_output=True, timeout=60)
            ffmpeg("-f","lavfi","-i","testsrc2=size=160x120:rate=25:duration=2",
                   "-f","lavfi","-i","sine=frequency=440:sample_rate=48000:duration=1",
                   "-c:v","libx264","-crf","12","-pix_fmt","yuv420p","-c:a","aac","-threads","2",source)
            ffmpeg("-i",source,"-itsoffset","0.020","-i",source,
                   "-map","0:v:0","-map","1:a:0","-c","copy",shifted)
            self.assertEqual(audio_hash(source,0),audio_hash(shifted,0))
            self.assertEqual(verify_packet_timing(source,source,50,1),(0.0,[0.0]))
            with self.assertRaisesRegex(ValueError,"audio packet timing changed"):
                verify_packet_timing(source,shifted,50,1)
            self.assertNotEqual(audio_timing(source,0),audio_timing(shifted,0))

    def test_shared_strict_frame_and_every_audio_stream_gate(self):
        from decimal import Decimal
        frames = [Decimal("0"),Decimal("0.04")]
        packets = [((Decimal("0"),Decimal("0"),Decimal("0.02")),128,())]
        shifted = [((Decimal("0.02"),Decimal("0.02"),Decimal("0.02")),128,())]
        with patch("video_compression_pilot.frame_timestamps", return_value=frames), \
             patch("video_compression_pilot.audio_hash", return_value="same"), \
             patch("video_compression_pilot.audio_timing", side_effect=[packets,packets,packets,shifted]) as timing:
            with self.assertRaisesRegex(ValueError,"audio packet timing changed"):
                verify_packet_timing("source","candidate",2,2)
            self.assertEqual(timing.call_args_list[-1].args,("candidate",1))
        with patch("video_compression_pilot.frame_timestamps", side_effect=[frames,[Decimal("0"),Decimal("0.05")]]):
            with self.assertRaisesRegex(ValueError,"frame presentation timing changed"):
                verify_packet_timing("source","candidate",2,0)

    def test_output_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            self.assertEqual(checked_destination(root/"new"),root/"new")
            with self.assertRaises(ValueError):
                checked_destination(root)
            with self.assertRaises(ValueError):
                checked_destination(ROOT/"app"/"src"/"debug"/"assets"/"sweep")
            (root/"alias").symlink_to(ROOT/"app"/"src",target_is_directory=True)
            with self.assertRaises(ValueError):
                checked_destination(root/"alias"/"new")

    def test_rank_only_visible_guide_videos_and_size(self):
        size=1_000_000
        def row(name,**changes):
            return {**ROW,"file":name,"original_sha1":name[:40],"bytes":size,
                    "labels":[{"group":"guide","id":"guide:cpr"}],**changes}
        names=[ch*40+".mp4" for ch in "abcd"]
        index={names[0]:row(names[0]),names[1]:row(names[1],labels=[{"group":"medicine","id":"medicine:x"}]),
               names[2]:row(names[2]),names[3]:row(names[3],bytes=size-1)}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.apk"
            with zipfile.ZipFile(p,"w") as z:
                for n,r in index.items():
                    z.writestr("assets/media/review/"+n,b"x"*r["bytes"])
            with zipfile.ZipFile(p) as z, patch("video_profile_sweep.source_provenance",return_value={"fixture":True}) as check:
                self.assertEqual([x[0] for x in rank_sources(z,index,{names[2]}, {}, {"cpr"})],[names[0]])
                self.assertEqual(check.call_count,1)

    def test_preflight_short_h264_and_explicit_reasons(self):
        v={"codec_type":"video","codec_name":"h264","pix_fmt":"yuv420p","width":640,"height":360}
        base={"streams":[v,{"codec_type":"audio"}],"format":{"duration":"12.5"}}
        self.assertIsNone(preflight(base))
        for changes,reason in (
            ({"codec_name":"vp9"},"unsupported_codec_or_pixel_format"),
            ({"width":641},"unsupported_dimensions"),
            ({"side_data_list":[{}]},"unsupported_rotation_or_side_data"),
            ({"color_transfer":"smpte2084"},"unsupported_interlace_or_hdr"),
            ({"height":None},"invalid_stream_metadata"),
        ):
            with self.subTest(changes=changes):
                self.assertEqual(preflight({**base,"streams":[{**v,**changes}]}),reason)
        for duration in ("NaN","inf","0","91","-1"):
            self.assertEqual(preflight({**base,"format":{"duration":duration}}),"duration_outside_pilot_budget")
        self.assertEqual(preflight({**base,"streams":[v,v]}),"unsupported_stream_layout")
        self.assertEqual(preflight({**base,"streams":[v,{"codec_type":"subtitle"}]}),"unsupported_stream_layout")

    def test_medium_size_rank_prioritizes_short_candidate_budget(self):
        names=[ch*40+".mp4" for ch in "abcd"]
        sizes=[11_000_000,5_000_000,2_000_000,13_000_000]
        index={n:{**ROW,"file":n,"original_sha1":n[:40],"bytes":size,
                  "labels":[{"group":"guide","id":"guide:cpr"}]} for n,size in zip(names,sizes)}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.apk"
            with zipfile.ZipFile(p,"w",compression=zipfile.ZIP_DEFLATED) as z:
                for n,r in index.items():
                    z.writestr("assets/media/review/"+n,b"x"*r["bytes"])
            with zipfile.ZipFile(p) as z, patch("video_profile_sweep.source_provenance",return_value={"fixture":True}):
                self.assertEqual([r[0] for r in rank_sources(z,index,set(), {}, {"cpr"})],[names[1],names[2],names[0]])

    def test_actual_quarantined_sources_are_not_encoding_candidates(self):
        # Actual single-topic records in verified audit 15909642315.
        rows = {
            "334fea47c97a25d03a49c4d47b758da6e5578e68.mp4": "embedded-object",
            "4b0ee1fe531929979ad457fe88bcdca3c3f21aa9.mp4": "imminent-birth",
            "c983f8fb1473227d8003fd045ab825f7ce4fa90f.mp4": "scene-safety",
            "d74e36ebe23ce62282747ef87d9e3dca678ef218.mp4": "scene-safety",
            "e3bce16a7498c078bc7ce8d4b5f6eefd111f94c9.mp4": "scene-safety",
        }
        quarantine = {}
        index = {}
        for name, topic in rows.items():
            quarantine.setdefault(topic, []).append(name[:16])
            index[name] = {"labels": [{"group": "guide", "id": "guide:" + topic}],
                           "bytes": 5_000_000, "sha256": "a"*64}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"fixture.apk"
            with zipfile.ZipFile(p, "w"):
                pass
            with zipfile.ZipFile(p) as z, patch("video_profile_sweep.source_provenance") as check:
                self.assertEqual(rank_sources(z,index,set(),quarantine,set(rows.values())), [])
                check.assert_not_called()

    def test_mixed_association_retains_only_eligible_known_guide(self):
        name = "a"*40 + ".mp4"
        row = {"labels": [None, {"group":"guide","id":"guide:blocked"},
                          {"group":"guide","id":"guide:allowed"},
                          {"group":"guide","id":"guide:allowed"},
                          {"group":"guide","id":"guide:unknown"},
                          {"group":"medicine","id":"guide:other"},
                          {"group":"guide","id":7}]}
        self.assertEqual(visible_guide_topics(name,row,{"blocked":[name[:16]]},
                         {"blocked","allowed","other"}),["allowed"])
        self.assertEqual(visible_guide_topics(name,{"labels":None},{},{"allowed"}),[])
        special = "82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4"
        self.assertEqual(visible_guide_topics(special,{"labels":[{"group":"guide","id":"guide:unconscious"}]},
                         {},{"unconscious"}),[])

    def test_skip_only_exact_fully_measured_source_and_rank_largest(self):
        path = "review/" + "a"*40 + ".mp4"
        digest = "b"*64
        size = 5_000_000
        profiles = [{"crf": c, "status": "quality_or_savings_gate", "frames": 20,
                     "ssim": .99, "min_frame_ssim": .97, "original_sha256": digest,
                     "original_bytes": size} for c in PROFILES]
        entry = {"path": path, "source_sha256": digest, "source_bytes": size, "profiles": profiles}
        report = {"schema": 1, "profiles": list(PROFILES), "results": [entry]}
        keys = completed_source_keys(report)
        self.assertEqual(keys, {(path, digest, size)})
        def row(name, sha, count):
            return name, {"path": "review/"+name, "sha256": sha, "bytes": count}, {}
        exact = row("a"*40+".mp4", digest, size)
        changed = row("a"*40+".mp4", "c"*64, size)
        larger = row("d"*40+".mp4", digest, 11_000_000)
        smaller = row("e"*40+".mp4", digest, 2_000_000)
        self.assertEqual(next_sources([exact, changed, smaller, larger], keys),
                         [changed, smaller, larger])
        self.assertEqual(next_sources([exact, changed, smaller, larger], keys, True),
                         [larger, changed, smaller])
        for incomplete in (profiles[:2], [profiles[0], profiles[0], profiles[2]],
                           [{**profiles[0], "frames": 0}, *profiles[1:]]):
            self.assertEqual(completed_source_keys({**report, "results": [{**entry, "profiles": incomplete}]}), set())
        with self.assertRaises(ValueError):
            completed_source_keys({**report, "results": [{**entry, "profiles": [{**profiles[0], "original_sha256": "f"*64}, *profiles[1:]]}]})
        with self.assertRaises(ValueError):
            completed_source_keys({**report, "results": [{**entry, "path": "../bad.mp4"}]})

    def test_cumulative_history_and_duplicate_reports(self):
        def report(name):
            digest = name * 64
            return {"schema": 1, "profiles": list(PROFILES), "results": [{
                "path": "review/" + name * 40 + ".mp4", "source_sha256": digest, "source_bytes": 1000,
                "profiles": [{"crf": c, "status": "quality_or_savings_gate", "frames": 20,
                              "ssim": .99, "min_frame_ssim": .97, "original_sha256": digest,
                              "original_bytes": 1000} for c in PROFILES]}]}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            one, two, copy = (root / n for n in ("one.json", "two.json", "copy.json"))
            one.write_text(json.dumps(report("a")))
            two.write_text(json.dumps(report("b")))
            copy.write_bytes(one.read_bytes())
            keys, digests = load_prior_reports([one, two, copy])
            self.assertEqual(len(keys), 2)
            self.assertEqual(len(digests), 2)
            self.assertEqual(keys, completed_source_keys(report("a")) | completed_source_keys(report("b")))
            with self.assertRaises(ValueError):
                load_prior_reports([one] * 11)
            alias = root / "alias"
            alias.symlink_to(one)
            with self.assertRaises(ValueError):
                load_prior_reports([alias])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_real_visual_samples_are_exact_bounded_and_separate(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, stage = root/"source.mp4", root/"report"
            stage.mkdir()
            subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
                            "testsrc2=size=160x120:rate=25:duration=2","-c:v","libx264",
                            "-pix_fmt","yuv420p","-threads","1",str(source)],
                           check=True,capture_output=True,timeout=60)
            before = hashlib.sha256(source.read_bytes()).hexdigest()
            rows = sample_visual(source, "a"*40+".mp4", 2, stage)
            self.assertEqual([r["time_seconds"] for r in rows], [.2,.7,1.2,1.7])
            self.assertEqual(len(list(stage.rglob("*.jpg"))),4)
            for row in rows:
                payload = (stage/row["file"]).read_bytes()
                self.assertEqual(payload[:2],b"\xff\xd8")
                self.assertEqual(hashlib.sha256(payload).hexdigest(),row["sha256"])
                self.assertEqual(len(payload),row["bytes"])
                self.assertLessEqual(len(payload),500000)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),before)
            with self.assertRaises(ValueError):
                sample_visual(source,"../bad.mp4",2,stage)
            with self.assertRaises(ValueError):
                sample_visual(source,"a"*40+".mp4",2,stage)

    def test_only_complete_quality_measurements_count(self):
        valid = {"status":"candidate","frames":15,"ssim":.99,"min_frame_ssim":.96}
        rejected = {**valid,"status":"quality_or_savings_gate","ssim":.9}
        rows = [{"profiles":[valid,rejected,{"status":"failed"},
                             {**valid,"frames":False},{**valid,"ssim":float("nan")},
                             {**valid,"min_frame_ssim":-1}]},
                {"status":"unsupported_source","profiles":[]}]
        self.assertEqual(measured_profile_count(rows),2)
        self.assertEqual(measured_profile_count([{"profiles":[{"status":"failed"}]}]),0)

if __name__=="__main__":
    unittest.main()
