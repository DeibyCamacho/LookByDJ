from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from .forms import CalificacionForm
from .models import Calificacion


def _es_autor(request, calificacion):
    """Solo el cliente que escribió la calificación puede cambiarla."""
    return calificacion.cliente_id == request.user.pk


def lista_calificaciones(request):
    calificaciones = Calificacion.objects.select_related(
        'cliente', 'local', 'profesional'
    ).order_by('-pk')
    pagina = Paginator(calificaciones, 20).get_page(request.GET.get('page'))
    return render(
        request,
        'calificaciones/lista.html',
        {'calificaciones': pagina, 'page_obj': pagina},
    )


@login_required
def crear_calificacion(request):
    if request.method == 'POST':
        form = CalificacionForm(request.POST, cliente=request.user)
        if form.is_valid():
            calificacion = form.save(commit=False)
            calificacion.cliente = request.user
            try:
                calificacion.full_clean()
                calificacion.save()
            except ValidationError as exc:
                form.add_error(None, exc)
            except IntegrityError:
                form.add_error(None, 'Ya calificaste este local o profesional.')
            else:
                messages.success(request, '¡Gracias por tu calificación!')
                # Destino conservado para las pruebas existentes.
                return redirect('calificaciones:lista')
    else:
        form = CalificacionForm(cliente=request.user)
    return render(request, 'calificaciones/crear.html', {'form': form})


def detalle_calificacion(request, pk):
    calificacion = get_object_or_404(
        Calificacion.objects.select_related('cliente', 'local', 'profesional'),
        pk=pk,
    )
    return render(
        request,
        'calificaciones/detalle.html',
        {'calificacion': calificacion},
    )


@login_required
def editar_calificacion(request, pk):
    calificacion = get_object_or_404(Calificacion, pk=pk)
    if not _es_autor(request, calificacion):
        raise Http404('No puedes editar esta calificación.')

    if request.method == 'POST':
        form = CalificacionForm(
            request.POST, instance=calificacion, cliente=calificacion.cliente
        )
        if form.is_valid():
            form.save()
            messages.success(request, 'Calificación actualizada.')
            return redirect('calificaciones:detalle', pk=calificacion.pk)
    else:
        form = CalificacionForm(instance=calificacion, cliente=calificacion.cliente)
    return render(request, 'calificaciones/editar.html', {
        'form': form,
        'calificacion': calificacion,
    })


@login_required
def eliminar_calificacion(request, pk):
    calificacion = get_object_or_404(Calificacion, pk=pk)
    if not _es_autor(request, calificacion):
        raise Http404('No puedes eliminar esta calificación.')

    if request.method == 'POST':
        calificacion.delete()
        messages.success(request, 'Calificación eliminada.')
        return redirect('calificaciones:lista')
    return render(request, 'calificaciones/eliminar.html', {
        'calificacion': calificacion,
    })
