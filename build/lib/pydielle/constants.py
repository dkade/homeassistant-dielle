"""Protocol constants. Every value carries its evidence source."""

# Transport (statically confirmed: controllers.js inviaTcp..4, tcp-services.js)
DEFAULT_TCP_PORT = 80
CONNECT_TIMEOUT_S = 3.0
RESPONSE_TIMEOUT_S = 5.0  # >= app's 4.5 s worst case
SEND_DELAY_S = 0.5  # app waits 500 ms after connect before send (controllers.js:2076)
MAX_RESPONSE_BYTES = 10_000  # app receive buffer size (controllers.js:2050)
RETRY_DELAYS_S = (2.0, 4.0)  # bounded, exponential-ish backoff for reads

# Discovery (statically confirmed: controllers.js inviaUdp:2368, cercaUdp:2302)
UDP_BROADCAST_PORT = 6666  # app binds the client here and sends to broadcast
UDP_REPLY_PORT = 5555  # controller answers here
UDP_DISCOVERY_BROADCAST = '["CF4","0"]'
UDP_DISCOVERY_TIMEOUT_S = 6.0  # app cercaUdp delay

# Frame markers (statically confirmed)
FRAME_START = '["'
FRAME_END = '"]'

# Synthetic transport-failure frames (services.js COMSERVICE:58-61, controllers.js:2115)
REF_VERB = "REF"
TOU_VERB = "TOU"
ERR_VERB = "ERR"

# Filemap conventions (services.js aggiungi_server:2194-2197, 2177)
COMANDO_LOG_STATE_INDEX = 0  # comandi_log[0] is the state read code
COMANDO_LOG_ERROR_INDEX = 1  # comandi_log[1] is the error read code
COMANDO_MAINVALUES_LABEL = "519_MAINVALUES"

# Protocol families (services.js comunicazione / traducicodifica:480)
FAMILY_SYEVO = "syevo"
FAMILY_TWOWAYS = "2ways"
