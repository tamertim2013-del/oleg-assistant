from pathlib import Path
import pytest
from app.skills.catalog import SkillCatalog
from app.skills.media_download import YtDlpSkill, MediaDownloadError
from app.skills.workflows import WorkflowPlanner

def test_catalog_contains_three_video_repositories():
    items = SkillCatalog().list()
    assert {x['id'] for x in items} == {'yt-dlp', 'autoclip', 'postiz'}
    assert next(x for x in items if x['id']=='yt-dlp')['status'] == 'wrapper_ready_install_required'

def test_workflow_marks_publish_for_approval():
    plan = WorkflowPlanner().preview()
    assert [x['skill'] for x in plan] == ['yt-dlp', 'autoclip', 'postiz', 'postiz']
    assert plan[-1]['approval_required'] is True
    assert not any(x['approval_required'] for x in plan[:-1])

def test_ytdlp_rejects_non_http_and_credentials(tmp_path):
    skill = YtDlpSkill(tmp_path)
    for url in ('file:///etc/passwd', 'javascript:alert(1)', 'https://user:pass@example.com/video'):
        with pytest.raises(MediaDownloadError): skill.download(url)

def test_ytdlp_missing_binary_is_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr('app.skills.media_download.shutil.which', lambda _: None)
    with pytest.raises(MediaDownloadError, match='yt-dlp не найден'):
        YtDlpSkill(tmp_path).download('https://example.com/video')
