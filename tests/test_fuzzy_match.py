from logic.fuzzy_match import (tokens, score, folder_candidates, task_candidates,
                               pick_task, is_clear_winner)

F = [
    {"name": "sh0010", "path": "/shots/sq010/sh0010", "tasks": [{"name": "comp", "type": "Compositing"}, {"name": "roto", "type": "Roto"}]},
    {"name": "sh0020", "path": "/shots/sq010/sh0020", "tasks": [{"name": "comp", "type": "Compositing"}]},
    {"name": "sh0010", "path": "/shots/sq020/sh0010", "tasks": []},
    {"name": "bgPlate", "path": "/assets/bgPlate", "tasks": []},
]


def test_tokens_drop_zeros_and_separators():
    assert tokens("ABC_sh0010-v2") == ["abc", "sh", "10", "v", "2"]
    assert tokens("SH010") == tokens("sh_0010")


def test_case_and_zeros_score_high():
    assert score("SH010", "sh0010") >= 0.95


def test_different_shot_number_scores_low():
    assert score("sh0010", "sh0020") < 0.5


def test_path_numbers_resolve_sequence():
    best = folder_candidates("010_0020", F)[0]
    assert best[1]["path"] == "/shots/sq010/sh0020"
    best = folder_candidates("sq020_sh010", F)[0]
    assert best[1]["path"] == "/shots/sq020/sh0010"


def test_project_prefix_still_matches():
    c = folder_candidates("XYZ_sh0020", F)
    assert c[0][1]["path"] == "/shots/sq010/sh0020"


def test_ambiguous_is_not_clear_winner():
    c = folder_candidates("sh10", F)
    assert c[0][0] == c[1][0]
    assert not is_clear_winner(c)


def test_letters_only():
    c = folder_candidates("BG_plate", F)
    assert c and c[0][1]["name"] == "bgPlate"


def test_nothing_below_min_score():
    assert folder_candidates("sh9999", F) == []


def test_tasks():
    tasks = F[0]["tasks"]
    assert task_candidates("Roto", tasks)[0][1]["name"] == "roto"
    assert pick_task("cmp", tasks)["name"] == "comp"
    assert pick_task("lighting", tasks) is None
    assert pick_task("lighting", tasks, fallback_first=True)["name"] == "comp"
    assert [t["name"] for _, t in task_candidates("", tasks)] == ["comp", "roto"]
