import unittest
from types import SimpleNamespace
from trt_memory import tracked_allocator


class AllocatorTests(unittest.TestCase):
    def test_peak_over_overlapping_allocations_and_cleanup(self):
        addresses = iter([256, 512, 768])
        released = []
        cuda = SimpleNamespace(caching_allocator_alloc=lambda size: next(addresses),
                               caching_allocator_delete=released.append)
        a = tracked_allocator(SimpleNamespace(IGpuAllocator=object), SimpleNamespace(cuda=cuda))
        self.assertEqual(a.allocate(0, 256, 0), 0)
        first = a.allocate(10, 256, 0)
        second = a.allocate(20, 256, 0)
        self.assertTrue(a.deallocate(first))
        third = a.allocate(3, 256, 0)
        a.free(second)
        a.free(third)
        self.assertEqual((a.peak, a.current, a.calls, a.errors), (30, 0, 3, []))
        self.assertEqual(sorted(released), [256, 512, 768])

    def test_alignment_failure_returns_storage_without_counting_it(self):
        released = []
        cuda = SimpleNamespace(caching_allocator_alloc=lambda size: 33, caching_allocator_delete=released.append)
        a = tracked_allocator(SimpleNamespace(IGpuAllocator=object), SimpleNamespace(cuda=cuda))
        self.assertEqual(a.allocate(512, 256, 0), 0)
        self.assertEqual(released, [33])
        self.assertEqual(a.peak, 0)
        self.assertTrue(a.errors)
