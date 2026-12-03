""" THIS IS AN AUTOMATICALLY GENERATED FILE!"""
from __future__ import print_function
import json
from engine import primitives
from engine.core import requests
from engine.errors import ResponseParsingException
from engine import dependencies
req_collection = requests.RequestCollection([])
# Endpoint: /items, method: Get
request = requests.Request([
    primitives.restler_static_string("GET "),
    primitives.restler_static_string("/"),
    primitives.restler_static_string("api"),
    primitives.restler_static_string("/"),
    primitives.restler_static_string("v4"),
    primitives.restler_static_string("/"),
    primitives.restler_static_string("items"),
    primitives.restler_static_string("?"),
    primitives.restler_static_string("p1="),
    primitives.restler_custom_payload("bi_get_items_p1", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p2="),
    primitives.restler_custom_payload("bi_get_items_p2", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p3="),
    primitives.restler_custom_payload("bi_get_items_p3", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p4="),
    primitives.restler_custom_payload("bi_get_items_p4", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p5="),
    primitives.restler_custom_payload("bi_get_items_p5", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p6="),
    primitives.restler_custom_payload("bi_get_items_p6", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p7="),
    primitives.restler_custom_payload("bi_get_items_p7", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p8="),
    primitives.restler_custom_payload("bi_get_items_p8", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p9="),
    primitives.restler_custom_payload("bi_get_items_p9", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p10="),
    primitives.restler_custom_payload("bi_get_items_p10", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p11="),
    primitives.restler_custom_payload("bi_get_items_p11", quoted=False),
    primitives.restler_static_string("&"),
    primitives.restler_static_string("p12="),
    primitives.restler_custom_payload("bi_get_items_p12", quoted=False),
    primitives.restler_static_string(" HTTP/1.1\r\n"),
    primitives.restler_static_string("Accept: application/json\r\n"),
    primitives.restler_static_string("Host: localhost:8099\r\n"),
    primitives.restler_refreshable_authentication_token("authentication_token_tag"),
    primitives.restler_static_string("\r\n"),

],
requestId="/items"
)
req_collection.add_request(request)
