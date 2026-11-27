from datagen.distractors import add_distractors


def _rows():
    t2 = {"id": "s1", "tier": "t2", "text": "click search", "window": "Shop - Edge",
          "calls": [{"name": "click", "args": {"element_id": 2}}],
          "elements": [{"id": i, "role": "Button", "name": f"b{i}", "automation_id": "", "value": "", "parent": ""}
                       for i in range(1, 30)], "shown": None}
    t1 = [{"id": f"t{i}", "tier": "t1", "text": "mute", "window": "", "elements": None, "shown": None,
           "calls": [{"name": "mute", "args": {"on": True}}]} for i in range(200)]
    return [t2] + t1


def test_half_of_tier1_rows_get_an_unrelated_screen_with_calls_unchanged():
    out = add_distractors(_rows(), frac=0.5, seed=0)
    t1 = [r for r in out if r["tier"] == "t1"]
    with_screen = [r for r in t1 if r["shown"]]
    assert 70 <= len(with_screen) <= 130
    assert all(len(r["shown"]) == 15 and r["window"] == "Shop - Edge" for r in with_screen)
    assert all(r["calls"] == [{"name": "mute", "args": {"on": True}}] for r in t1)
    assert [r for r in out if r["tier"] == "t2"] == [_rows()[0]]


def test_deterministic():
    assert add_distractors(_rows(), seed=1) == add_distractors(_rows(), seed=1)


def test_eval_distractor_gives_every_tier1_record_a_screen():
    from eval.run_eval import with_distractor
    rows = _rows()
    out = with_distractor(rows)
    assert len(out) == 200 and all(r["elements"] and r["window"] == "Shop - Edge" for r in out)
    assert all(r["calls"] == [{"name": "mute", "args": {"on": True}}] for r in out)
