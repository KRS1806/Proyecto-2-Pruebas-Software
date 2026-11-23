from django import forms

from restaurante.models import CANTIDAD_MAXIMA_POR_PLATILLO, LARGO_REFERENCIA_PAGO, Mesa, Pedido, Platillo


class PlatilloForm(forms.ModelForm):
    class Meta:
        model = Platillo
        fields = ['codigo', 'nombre', 'descripcion', 'categoria', 'precio', 'disponible']


class AbrirPedidoForm(forms.Form):
    mesa = forms.ModelChoiceField(queryset=Mesa.objects.all())


class AgregarPlatilloForm(forms.Form):
    platillo = forms.ModelChoiceField(queryset=Platillo.objects.all())
    cantidad = forms.IntegerField(min_value=1, max_value=CANTIDAD_MAXIMA_POR_PLATILLO)


class PagoForm(forms.Form):
    metodo_pago = forms.ChoiceField(choices=Pedido.METODOS_PAGO, required=False)
    referencia_pago = forms.CharField(max_length=LARGO_REFERENCIA_PAGO, required=False)
