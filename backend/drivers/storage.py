from django.core.files.storage import FileSystemStorage


class PrivateDocumentStorage(FileSystemStorage):
    """
    Storage for sensitive driver documents.
    Files are stored locally but public URLs are prohibited.
    """

    def url(self, name):
        raise ValueError(
            "Private documents cannot be accessed through public URLs."
        )
