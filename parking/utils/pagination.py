"""分页工具：翻页保留筛选条件。"""
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator


def paginate(request, queryset, per_page=10):
    paginator = Paginator(queryset, per_page)
    try:
        page = paginator.page(request.GET.get("page") or 1)
    except PageNotAnInteger:
        page = paginator.page(1)
    except EmptyPage:
        page = paginator.page(paginator.num_pages)

    params = request.GET.copy()
    params.pop("page", None)
    params.pop("partial", None)
    querystring = params.urlencode()
    return page, querystring