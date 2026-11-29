"""兼容旧旁挂歌词的 YAML 词语，同时保留类型及结构校验。"""
import pytest
import yaml
from etk_music.models import MusicLyrics


@pytest.mark.parametrize("word", ["no", "No", "NO", "yes", "Yes", "YES", "on", "On", "ON", "off", "Off", "OFF"])
def test_legacy_yaml12_words_remain_text(word):
    content = f"""version: '1.0'
metadata:
  title: {word}
  artist: {word}
  instrumental: false
lines:
- text: {word}
  start_ms: 1000
  words:
  - text: {word}
    start_ms: 1000
"""
    value = MusicLyrics(provider="local", lyricsfile=content)
    assert value.synced_lyrics == f"[00:01.00]{word}"
    assert value.quality_rank == 4
    assert value.instrumental is False
    # 专用读者不能改变其他配置文件的 YAML 解析规则。
    assert isinstance(yaml.safe_load(f"value: {word}")["value"], bool)


@pytest.mark.parametrize("body", [
    "lines: [{text: true, start_ms: 1000}]",
    "lines: [{text: false, start_ms: 1000}]",
    "lines: [{text: !!bool no, start_ms: 1000}]",
    "lines: [{text: 123, start_ms: 1000}]",
    "lines: [{text: null, start_ms: 1000}]",
    "lines: [{text: no, start_ms: true}]",
    "lines: [{text: no, start_ms: -1}]",
    "lines: [{text: no, start_ms: 1000, end_ms: 500}]",
    "lines: [{text: no, text: yes, start_ms: 1000}]",
    "plain: &word no\nextra: *word",
    "plain: !!python/object:builtins.str {}",
])
def test_invalid_lyricsfile_is_still_rejected(body):
    content = "version: '1.0'\nmetadata: {title: Gee, artist: Singer}\n" + body
    assert MusicLyrics._parse_lyricsfile(content) is None


@pytest.mark.parametrize("flag", ["true", "True", "TRUE"])
def test_instrumental_boolean_remains_boolean(flag):
    value = MusicLyrics(provider="local", lyricsfile=f"version: '1.0'\nmetadata: {{title: Gee, artist: Singer, instrumental: {flag}}}")
    assert value.instrumental is True
    assert value.content is None
