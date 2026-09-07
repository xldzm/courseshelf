from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination


class LibraryPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = 'page_size'
    max_page_size = 100

    def get_page_size(self, request):
        value = request.query_params.get(self.page_size_query_param)
        if value is not None and value not in {'25', '50', '100'}:
            raise ValidationError({'page_size': 'Choose 25, 50 or 100.'})
        return super().get_page_size(request)
