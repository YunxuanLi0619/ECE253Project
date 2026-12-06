from eval import normalize, pdf_ground_truth


def test_pdf_ground_truth_matches_smoke_txt():
    got = normalize(pdf_ground_truth("data/pdf/smoke.pdf"))
    assert got == normalize(open("data/pdf/smoke.txt", encoding="utf-8").read())


def test_override_path_only_for_existing_files(tmp_path):
    from eval.groundtruth import override_path
    (tmp_path / "p07.txt").write_text("left column then right column", encoding="utf-8")
    assert override_path(tmp_path, "p07") == tmp_path / "p07.txt"
    assert override_path(tmp_path, "p08") is None
    assert override_path(None, "p07") is None


def test_two_column_extraction_keeps_all_text():
    whole = normalize(pdf_ground_truth("data/pdf/smoke.pdf", 1)).split()
    split = normalize(pdf_ground_truth("data/pdf/smoke.pdf", 1, columns=2)).split()
    # cutting at the page centre may split a word that straddles it, but no text is lost
    assert abs(len("".join(whole)) - len("".join(split))) <= 2
