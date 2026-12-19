from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image
from rest_framework.exceptions import ValidationError

from luminexa.uploads import validate_uploaded_image


def _png_bytes():
    buf = BytesIO()
    Image.new('RGB', (4, 4), 'teal').save(buf, format='PNG')
    return buf.getvalue()


class ValidateUploadedImageTests(SimpleTestCase):
    def test_real_png_is_accepted_and_rewound(self):
        upload = SimpleUploadedFile('photo.png', _png_bytes(), content_type='image/png')
        self.assertIs(validate_uploaded_image(upload), upload)
        self.assertEqual(upload.tell(), 0)

    def test_html_disguised_as_png_is_rejected(self):
        upload = SimpleUploadedFile(
            'photo.png', b'<html><script>alert(1)</script></html>', content_type='image/png'
        )
        with self.assertRaises(ValidationError):
            validate_uploaded_image(upload)

    def test_svg_is_rejected(self):
        upload = SimpleUploadedFile(
            'logo.svg', b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', content_type='image/svg+xml'
        )
        with self.assertRaises(ValidationError):
            validate_uploaded_image(upload)

    def test_oversized_file_is_rejected(self):
        upload = SimpleUploadedFile('big.png', b'0' * (3 * 1024 * 1024 + 1), content_type='image/png')
        with self.assertRaises(ValidationError):
            validate_uploaded_image(upload)
