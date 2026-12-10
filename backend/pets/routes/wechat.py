import json
from xml.etree import ElementTree

from flask import Blueprint, current_app, request

from ..moderation_worker import receive_result
from ..services.wechat_security import check_signature, decrypt_event
from ..support import ApiError

wechat = Blueprint("wechat", __name__)


def payload(raw):
    try:
        if raw.lstrip().startswith("<"):

            def unpack(node):
                return {c.tag: unpack(c) for c in node} if len(node) else node.text

            result = unpack(ElementTree.fromstring(raw))
        else:
            result = json.loads(raw)
        if isinstance(result, dict):
            return result
    except (ValueError, ElementTree.ParseError):
        pass
    raise ApiError("微信推送格式无效")


@wechat.route("/wechat/events", methods=["GET", "POST"])
def events():
    if request.method == "GET":
        check_signature(request.args)
        return request.args.get("echostr", "")
    outer = payload(request.get_data(as_text=True))
    event = payload(decrypt_event(request.args, outer.get("Encrypt")))
    if event.get("Event") == "wxa_media_check":
        trace = event.get("trace_id")
        if not isinstance(trace, str) or not trace:
            current_app.logger.warning("media callback missing trace_id")
            return "success"
        result = event.get("result")
        verdict = result.get("suggest") if isinstance(result, dict) else None
        if type(event.get("errcode")) is not int or event["errcode"] != 0 or verdict not in (
            "pass",
            "review",
            "risky",
        ):
            # A provider error has no verdict. The worker retries the unresolved
            # image at its deadline; duplicate callbacks must not spend attempts.
            current_app.logger.warning("media callback trace_suffix=%s errcode=%s without verdict",
                                       trace[-8:], event.get("errcode"))
            return "success"
        if not receive_result(trace, verdict):
            # The provider can push its result just before the worker commits the trace.
            current_app.logger.warning("media callback trace_suffix=%s awaiting trace", trace[-8:])
            return "retry", 503
        current_app.logger.info("media callback trace_suffix=%s verdict=%s", trace[-8:], verdict)
    return "success"
