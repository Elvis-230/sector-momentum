from datetime import datetime, date
import json
import pytest
from google.api_core.exceptions import NotFound, PreconditionFailed
from market_schedule import latest_completed_session
from refresh import publish


@pytest.mark.parametrize('now,expected',[
 ('2026-11-04T20:59:00+00:00','2026-11-03'), # before close
 ('2026-11-04T21:30:00+00:00','2026-11-03'), # within provider buffer
 ('2026-11-04T22:30:00+00:00','2026-11-04'),
 ('2026-11-07T23:00:00+00:00','2026-11-06'), # Saturday
 ('2026-11-26T23:00:00+00:00','2026-11-25'), # Thanksgiving
 ('2026-11-27T19:30:00+00:00','2026-11-27'), # early close
 ('2026-07-06T21:30:00+00:00','2026-07-06'), # daylight saving
])
def test_completed_sessions(now,expected):
 assert str(latest_completed_session(datetime.fromisoformat(now)))==expected


class Blob:
 def __init__(self,data=None): self.data=data;self.generation=1 if data else 0
 def reload(self):
  if self.data is None: raise NotFound('missing')
 def download_as_text(self,if_generation_match):
  assert if_generation_match==self.generation
  return json.dumps(self.data)
 def upload_from_string(self,payload,content_type,if_generation_match):
  if if_generation_match!=self.generation: raise PreconditionFailed('race')
  self.data=json.loads(payload);self.generation+=1

class Bucket:
 def __init__(self): self.blobs={}
 def blob(self,name): return self.blobs.setdefault(name,Blob())

def test_atomic_idempotent_and_no_rollback():
 b=Bucket(); r={'as_of':'2026-11-04','mode':'DRY_RUN'}
 assert publish(b,r)
 assert not publish(b,r)
 assert not publish(b,{'as_of':'2026-11-03'})
 assert b.blob('latest.json').data==r
 assert b.blob('history/2026-11-04.json').data==r

def test_upload_failure_preserves_previous():
 b=Bucket();b.blob('latest.json').data={'as_of':'2026-11-03'}
 def fail(*args,**kwargs): raise RuntimeError('upload failure')
 b.blob('latest.json').upload_from_string=fail
 with pytest.raises(RuntimeError): publish(b,{'as_of':'2026-11-04'})
 assert b.blob('latest.json').data=={'as_of':'2026-11-03'}
