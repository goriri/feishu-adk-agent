import lark_oapi as lark
import inspect

methods = []
for name, obj in inspect.getmembers(lark):
    methods.append(name)
print("lark module:", methods)

client_methods = []
for name, obj in inspect.getmembers(lark.Client):
    client_methods.append(name)
print("lark.Client:", client_methods)
