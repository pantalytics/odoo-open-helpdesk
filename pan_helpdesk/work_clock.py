# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from bisect import bisect_right

from pytz import utc


class WorkClock:
    """Working hours between two moments, for many of them on one calendar.

    The intervals are asked once for the whole period; `get_work_hours_count` asks
    them for every pair. Without a calendar every hour counts. Moments are naive UTC,
    as the ORM has them.
    """

    def __init__(self, calendar, start, stop):
        self.always = not calendar
        self.starts, self.stops, self.before = [], [], []
        if self.always or start >= stop:
            return
        batch = calendar._work_intervals_batch(utc.localize(start), utc.localize(stop))
        total = 0.0
        for begin, end, _attendance in batch[False]:
            begin, end = (
                moment.astimezone(utc).replace(tzinfo=None) for moment in (begin, end)
            )
            self.starts.append(begin)
            self.stops.append(end)
            self.before.append(total)
            total += (end - begin).total_seconds()

    def _worked(self, moment):
        """Seconds of work from the start of the period to this moment."""
        index = bisect_right(self.starts, moment) - 1
        if index < 0:
            return 0.0
        until = min(moment, self.stops[index])
        return self.before[index] + (until - self.starts[index]).total_seconds()

    def hours(self, start, stop):
        if start >= stop:
            return 0.0
        if self.always:
            return (stop - start).total_seconds() / 3600
        return (self._worked(stop) - self._worked(start)) / 3600
