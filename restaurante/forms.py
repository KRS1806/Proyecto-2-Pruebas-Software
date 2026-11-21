from django import forms

from restaurante.models import Mesa, Pedido, Platillo


class PlatilloForm(forms.ModelForm):
    class Meta:
        model = Platillo
        fields = ['codigo', 'nombre', 'descripcion', 'categoria', 'precio', 'disponible']


class AbrirPedidoForm(forms.Form):
    mesa = forms.ModelChoiceField(queryset=Mesa.objects.all())


class AgregarPlatilloForm(forms.Form):
    platillo = forms.ModelChoiceField(queryset=Platillo.objects.all())
    cantidad = forms.IntegerField(min_value=1, max_value=100)


class PagoForm(forms.Form):
    metodo_pago = forms.ChoiceField(choices=Pedido.METODOS_PAGO, required=False)
    referencia_pago = forms.CharField(max_length=20, required=False)
