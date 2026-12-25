import unittest

from note_properties.properties import PropertyValue, PropertyState


class TestPropertyValue(unittest.TestCase):

    def test_value(self):
        item = PropertyValue.of('Мои размышления')

        self.assertEqual(item.state, PropertyState.VALUE)
        self.assertEqual(item.value, 'Мои размышления')
        self.assertIsNone(item.error)
        self.assertTrue(item.has_value)

    def test_absent(self):
        item = PropertyValue.absent()

        self.assertEqual(item.state, PropertyState.ABSENT)
        self.assertIsNone(item.value)
        self.assertIsNone(item.error)
        self.assertFalse(item.has_value)

    def test_not_applicable(self):
        item = PropertyValue.not_applicable()

        self.assertEqual(item.state, PropertyState.NOT_APPLICABLE)
        self.assertIsNone(item.value)
        self.assertIsNone(item.error)
        self.assertFalse(item.has_value)

    def test_failure(self):
        item = PropertyValue.failure('Тестовая ошибка')

        self.assertEqual(item.state, PropertyState.ERROR)
        self.assertIsNone(item.value)
        self.assertEqual(item.error, 'Тестовая ошибка')
        self.assertFalse(item.has_value)


if __name__ == '__main__':
    unittest.main()
