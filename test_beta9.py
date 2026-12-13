from concurrent.futures import Future
from io import StringIO
import json
import os
import unittest
from unittest.mock import Mock,patch

import backend
import locations
from test_beta8 import SAMPLE


class Locations(unittest.TestCase):
    def test_sample_order(self):
        rows=locations.parse(SAMPLE)
        self.assertEqual([r[0] for r in rows],['Toronto','Chicago','Montreal','Atlanta','New York'])

    def test_cached_order(self):
        rows=[[city,'Canada','CA',delay] for city,delay in
              [('A',''),('B','100 ms'),('C','9.5 ms'),('D','9 ms'),('E','unknown')]]
        self.assertEqual([r[0] for r in locations.ordered(rows)],list('DCBAE'))

    def request(self,state,command=b'L',error=False):
        reader,writer=os.pipe()
        os.write(writer,command)
        os.close(writer)
        pool=Mock()
        result=Future()
        if error:
            result.set_exception(RuntimeError('internal'))
        else:
            result.set_result(locations.parse(SAMPLE))
        pool.submit.return_value=result
        with os.fdopen(reader) as stream,patch('sys.stdin',stream),patch('sys.stdout',new_callable=StringIO) as out,patch.object(backend,'poll_snapshot',return_value=state):
            backend.monitor(None,pool)
            events=[json.loads(line) for line in out.getvalue().splitlines()]
        return pool,[event['catalog'] for event in events if 'catalog' in event]

    def test_monitor(self):
        pool,results=self.request(dict(mode='offline',guard=False))
        pool.submit.assert_called_once_with(backend.location_list)
        self.assertEqual(results,[locations.parse(SAMPLE)])

    def test_blocked(self):
        for mode,guard in [('online',False),('external',False),('offline',True),('offline',None),('login',False)]:
            pool,results=self.request(dict(mode=mode,guard=guard))
            pool.submit.assert_not_called()
            self.assertEqual(results,[[]])

    def test_failure(self):
        self.assertEqual(self.request(dict(mode='offline',guard=False),error=True)[1],[[]])

    def test_no_arbitrary_requests(self):
        pool,results=self.request(dict(mode='offline',guard=False),b'X')
        pool.submit.assert_not_called()
        self.assertEqual(results,[])
