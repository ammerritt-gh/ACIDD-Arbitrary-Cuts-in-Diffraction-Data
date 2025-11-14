"""
Unit tests for ImgReader class.

These tests verify the basic functionality of the ImgReader class
without requiring actual .img files (using mock data).
"""

import unittest
from unittest.mock import Mock, patch, MagicMock
import numpy as np
from arby_cut import ImgReader


class TestImgReaderInitialization(unittest.TestCase):
    """Test ImgReader initialization."""
    
    def test_init_without_file(self):
        """Test initialization without a file."""
        reader = ImgReader()
        self.assertIsNone(reader.filepath)
        self.assertIsNone(reader.image)
        self.assertIsNone(reader.data)
        self.assertIsNone(reader.header)
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_init_with_file(self, mock_fabio_open):
        """Test initialization with a file."""
        mock_image = Mock()
        mock_image.data = np.zeros((10, 10))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        self.assertEqual(reader.filepath, "test.img")
        self.assertIsNotNone(reader.image)
        self.assertIsNotNone(reader.data)


class TestImgReaderFileOperations(unittest.TestCase):
    """Test file operations."""
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_open_file(self, mock_fabio_open):
        """Test opening a file."""
        mock_image = Mock()
        mock_image.data = np.array([[1, 2], [3, 4]])
        mock_image.header = {'key': 'value'}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader()
        reader.open("test.img")
        
        self.assertEqual(reader.filepath, "test.img")
        self.assertIsNotNone(reader.data)
        self.assertIsNotNone(reader.header)
        mock_fabio_open.assert_called_once_with("test.img")
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_open_file_error(self, mock_fabio_open):
        """Test handling of file open errors."""
        mock_fabio_open.side_effect = Exception("File not found")
        
        reader = ImgReader()
        with self.assertRaises(IOError):
            reader.open("nonexistent.img")
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_close_file(self, mock_fabio_open):
        """Test closing a file."""
        mock_image = Mock()
        mock_image.data = np.zeros((10, 10))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        reader.close()
        
        self.assertIsNone(reader.filepath)
        self.assertIsNone(reader.image)
        self.assertIsNone(reader.data)
        self.assertIsNone(reader.header)


class TestImgReaderDataAccess(unittest.TestCase):
    """Test data access methods."""
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_data(self, mock_fabio_open):
        """Test getting image data."""
        test_data = np.array([[1, 2], [3, 4]])
        mock_image = Mock()
        mock_image.data = test_data
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        data = reader.get_data()
        
        np.testing.assert_array_equal(data, test_data)
    
    def test_get_data_no_file(self):
        """Test getting data when no file is open."""
        reader = ImgReader()
        with self.assertRaises(RuntimeError):
            reader.get_data()
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_shape(self, mock_fabio_open):
        """Test getting image shape."""
        mock_image = Mock()
        mock_image.data = np.zeros((100, 200))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        shape = reader.get_shape()
        
        self.assertEqual(shape, (100, 200))
    
    def test_get_shape_no_file(self):
        """Test getting shape when no file is open."""
        reader = ImgReader()
        with self.assertRaises(RuntimeError):
            reader.get_shape()
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_header(self, mock_fabio_open):
        """Test getting header."""
        test_header = {'key1': 'value1', 'key2': 'value2'}
        mock_image = Mock()
        mock_image.data = np.zeros((10, 10))
        mock_image.header = test_header
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        header = reader.get_header()
        
        self.assertEqual(header, test_header)
    
    def test_get_header_no_file(self):
        """Test getting header when no file is open."""
        reader = ImgReader()
        with self.assertRaises(RuntimeError):
            reader.get_header()


class TestImgReaderPixelOperations(unittest.TestCase):
    """Test pixel-level operations."""
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_pixel_value(self, mock_fabio_open):
        """Test getting pixel value."""
        test_data = np.array([[1.0, 2.0], [3.0, 4.0]])
        mock_image = Mock()
        mock_image.data = test_data
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        
        self.assertEqual(reader.get_pixel_value(0, 0), 1.0)
        self.assertEqual(reader.get_pixel_value(1, 0), 2.0)
        self.assertEqual(reader.get_pixel_value(0, 1), 3.0)
        self.assertEqual(reader.get_pixel_value(1, 1), 4.0)
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_pixel_value_out_of_bounds(self, mock_fabio_open):
        """Test getting pixel value with out of bounds coordinates."""
        mock_image = Mock()
        mock_image.data = np.zeros((10, 10))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        
        with self.assertRaises(IndexError):
            reader.get_pixel_value(20, 20)
    
    def test_get_pixel_value_no_file(self):
        """Test getting pixel value when no file is open."""
        reader = ImgReader()
        with self.assertRaises(RuntimeError):
            reader.get_pixel_value(0, 0)


class TestImgReaderCoordinates(unittest.TestCase):
    """Test coordinate operations."""
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_internal_coordinates(self, mock_fabio_open):
        """Test getting internal coordinates."""
        mock_image = Mock()
        mock_image.data = np.zeros((100, 100))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        coords = reader.get_internal_coordinates(50, 30)
        
        self.assertEqual(coords, {'x': 50, 'y': 30})
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_internal_coordinates_out_of_bounds(self, mock_fabio_open):
        """Test internal coordinates with out of bounds values."""
        mock_image = Mock()
        mock_image.data = np.zeros((10, 10))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        
        with self.assertRaises(IndexError):
            reader.get_internal_coordinates(20, 20)
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_external_coordinates_default(self, mock_fabio_open):
        """Test getting external coordinates with default mapping."""
        mock_image = Mock()
        mock_image.data = np.zeros((100, 100))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img", pixel_converter=None)
        coords = reader.get_external_coordinates(50, 30)
        
        self.assertIn('H', coords)
        self.assertIn('K', coords)
        self.assertIn('L', coords)
        self.assertEqual(coords['H'], 50.0)
        self.assertEqual(coords['K'], 30.0)
        self.assertEqual(coords['L'], 0.0)
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_external_coordinates_with_header(self, mock_fabio_open):
        """Test getting external coordinates with header info."""
        mock_image = Mock()
        mock_image.data = np.zeros((100, 100))
        mock_image.header = {
            'H_START': '1.0',
            'H_STEP': '0.1',
            'K_START': '2.0',
            'K_STEP': '0.2',
            'L_VALUE': '3.0'
        }
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img", pixel_converter=None)
        coords = reader.get_external_coordinates(10, 5)
        
        self.assertAlmostEqual(coords['H'], 2.0, places=5)  # 1.0 + 10*0.1
        self.assertAlmostEqual(coords['K'], 3.0, places=5)  # 2.0 + 5*0.2
        self.assertEqual(coords['L'], 3.0)

    @patch('arby_cut.img_reader.fabio.open')
    def test_get_external_coordinates_uses_converter(self, mock_fabio_open):
        """Pixel converter should override fallback mapping when available."""
        mock_image = Mock()
        mock_image.data = np.zeros((20, 20))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image

        class DummyConverter:
            def pixel_to_hkl(self, x, y):
                return (x * 0.1, y * -0.2, 1.5)

        reader = ImgReader("test.img", pixel_converter=DummyConverter())
        coords = reader.get_external_coordinates(4, 6)

        self.assertAlmostEqual(coords['H'], 0.4)
        self.assertAlmostEqual(coords['K'], -1.2)
        self.assertAlmostEqual(coords['L'], 1.5)
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_external_coordinates_out_of_bounds(self, mock_fabio_open):
        """Test external coordinates with out of bounds values."""
        mock_image = Mock()
        mock_image.data = np.zeros((10, 10))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        
        with self.assertRaises(IndexError):
            reader.get_external_coordinates(20, 20)


class TestImgReaderPixelInfo(unittest.TestCase):
    """Test combined pixel info operations."""
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_get_pixel_info(self, mock_fabio_open):
        """Test getting complete pixel information."""
        test_data = np.array([[1.0, 2.0], [3.0, 4.0]])
        mock_image = Mock()
        mock_image.data = test_data
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        info = reader.get_pixel_info(1, 0)
        
        self.assertIn('internal', info)
        self.assertIn('external', info)
        self.assertIn('value', info)
        
        self.assertEqual(info['internal'], {'x': 1, 'y': 0})
        self.assertEqual(info['value'], 2.0)
        self.assertIn('H', info['external'])
        self.assertIn('K', info['external'])
        self.assertIn('L', info['external'])


class TestImgReaderContextManager(unittest.TestCase):
    """Test context manager functionality."""
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_context_manager(self, mock_fabio_open):
        """Test using ImgReader as a context manager."""
        mock_image = Mock()
        mock_image.data = np.zeros((10, 10))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        with ImgReader("test.img") as reader:
            self.assertIsNotNone(reader.data)
            self.assertEqual(reader.filepath, "test.img")
        
        # After exiting context, reader should be closed
        self.assertIsNone(reader.data)
        self.assertIsNone(reader.filepath)


class TestImgReaderRepr(unittest.TestCase):
    """Test string representation."""
    
    def test_repr_no_file(self):
        """Test repr when no file is open."""
        reader = ImgReader()
        self.assertEqual(repr(reader), "ImgReader(no file open)")
    
    @patch('arby_cut.img_reader.fabio.open')
    def test_repr_with_file(self, mock_fabio_open):
        """Test repr when file is open."""
        mock_image = Mock()
        mock_image.data = np.zeros((10, 20))
        mock_image.header = {}
        mock_fabio_open.return_value = mock_image
        
        reader = ImgReader("test.img")
        self.assertEqual(repr(reader), "ImgReader(filepath='test.img', shape=(10, 20))")


if __name__ == '__main__':
    unittest.main()
