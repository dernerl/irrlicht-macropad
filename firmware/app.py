"""What the macropad does: pages, questions, timer, idle wisp.

Hardware-free: App gets the key presses, talks to the screens and the serial
port only through the objects it is given, and takes the time as an argument.
So tests/test_app.py can drive it on a desktop. Must sit next to code.py on
MACROPAD.
"""

import boot_screen
import focus_timer
from display_protocol import PAGES, attention_is_news, page_data

MASCOT_DURATION = 5  # seconds the boot screen stays up
# After this long without key or encoder input the wisp comes back, even over an
# open question. The next input brings the question or usage back; a new
# question shows up right away and restarts the timer.
IDLE_TIMEOUT_S = 5 * 60
# An entered page (session selection, volume) is left after this long without input.
MODE_TIMEOUT_S = 6
# How long without a new serial line before the screen falls back to
# "disconnected". The daemon polls every 3 s (POLL_INTERVAL_S in
# irrlicht_daemon.py); four times that absorbs normal jitter/latency without
# showing stale values for long after a real connection loss.
SERIAL_TIMEOUT_S = 12

# Button 1 stays local (mascot, leave an entered page); the daemon on the Mac
# handles 2-6. The encoder push (7) acts on the visible page, see App.on_knob.
DAEMON_BUTTONS = (2, 3, 4, 5, 6)
# Hold buttons also report the release: button 2 = push-to-talk for Handy.
HOLD_BUTTONS = (2,)


class App:
    def __init__(self, screens, send, receive, now):
        """screens = screens.Screens; send(event) and receive() talk to the daemon."""
        self.screens = screens
        self.send = send
        self.receive = receive
        self.now = now

        self.page = 0  # index into PAGES
        self.entered = None  # name of the entered page, or None
        self.entered_until = 0
        self.current_screen = "mascot"  # or "page"; stays the same under a question
        self.question_up = False  # the question screen covers everything

        # From the daemon; None = none yet
        self.latest_payload = {}
        self.last_serial_update = None
        self.sessions_page = None
        self.detail_page = None
        self.attention = None

        self.selected = 0  # session row while the list is entered
        self.selected_id = None
        self.detail_index = 0  # session the detail page asks for
        self.question_index = 0  # which waiting question is shown, oldest = 0
        self.attention_hidden = False  # the open question was switched away for the pages

        self.timer = focus_timer.FocusTimer()
        self.timer_done = False  # the last timer ran out; the page says so until the next one
        self.blink_until = 0  # the end of a timer blinks the timer page until then or any input

        self.boot_time = now
        self.manual_override = False  # once button 1 or the encoder was used, the boot timer no longer switches
        self.home_on = False  # boot is over: clock and counts instead of the project name
        self.last_input = now
        self.idle_mascot = False  # wisp is up because of IDLE_TIMEOUT_S, not because of button 1

        self.next_blink = now + boot_screen.BLINK_INTERVAL
        self.blinking_until = 0
        self.last_bob = now
        self.bob_index = 0
        self.last_frame = now
        self.frame_step = 0
        self.last_heartbeat = now

    def step(self, now, pressed, released, steps):
        """One round of the main loop. The order matters: input first, then
        the timer, then news from the daemon, and button 1 on what is up then."""
        self.now = now
        if now - self.last_heartbeat >= 10:
            print("running for {}s".format(round(now - self.boot_time)))
            self.last_heartbeat = now

        pressed, push, steps = self.wake(pressed, released, steps)
        self.send_keys(pressed, released)
        if steps or push:
            self.on_knob(steps, push)
        if self.entered is not None and now >= self.entered_until:
            self.leave_page()
        self.run_timer()

        payload = self.receive()
        if payload is not None:
            self.on_payload(payload)
        elif self.last_serial_update is not None and now - self.last_serial_update >= SERIAL_TIMEOUT_S:
            self.on_disconnect()

        if 1 in pressed:
            self.on_button_1()
        self.check_idle()
        self.check_boot()
        self.animate_wisp()

    # --- Switching screens ---

    def show(self, screen):
        self.current_screen = screen
        self.screens.show("mascot" if screen == "mascot" else PAGES[self.page])

    def cover(self, question):
        self.question_up = question
        self.screens.cover(question)

    def request_page(self):
        """Ask the daemon for the visible page's data (answered right away)."""
        event = {"page": PAGES[self.page]}
        if PAGES[self.page] == "detail":
            event["index"] = self.detail_index
        self.send(event)

    # --- Input ---

    def wake(self, pressed, released, steps):
        """Use up the input that stops the blinking or wakes the idle wisp.

        Returns what is left: pressed keys, encoder push, encoder steps.
        """
        push = 7 in pressed
        now = self.now
        if self.blink_until and (pressed or steps):
            # The first input after a timer ran out only stops the blinking.
            self.blink_until = 0
            self.screens.hide_timer(False)
            pressed = [number for number in pressed if number not in (1, 7)]
            push = False
            steps = 0
            self.last_input = now
        if pressed or released or steps:
            self.last_input = now
            # Wake up only if the idle wisp is actually on screen.
            if self.idle_mascot and self.current_screen == "mascot" and not self.question_up:
                # Button 1, the push and the turn are used up for waking, otherwise
                # they would switch right on; 2-6 work as usual.
                pressed = [number for number in pressed if number not in (1, 7)]
                push = False
                steps = 0
                self.show("page")
                if self.attention is not None and not self.attention_hidden:
                    self.cover(True)
                print("Input: back from the wisp")
            self.idle_mascot = False
        return pressed, push, steps

    def send_keys(self, pressed, released):
        for number in pressed:
            if number in DAEMON_BUTTONS:
                self.send_button(number)
        for number in released:
            if number in HOLD_BUTTONS:
                self.send_button(number, released=True)

    def send_button(self, number, released=False):
        """For button 6 the daemon picks the next session itself (round robin)."""
        event = {"button": number}
        if released:
            event["released"] = True
        self.send(event)

    def on_knob(self, steps, push):
        self.manual_override = True
        if self.question_up:
            # Turning goes through the waiting questions, past either end to
            # the pages; pressing brings the shown session to the front (the
            # question stays until it is answered).
            if push:
                self.send({"focus": self.attention["session_id"]})
                print("Encoder: focus", self.attention["session_id"])
            if steps and 0 <= self.question_index + steps < self.attention["count"]:
                self.question_index += steps
                self.send({"question": self.question_index})
            elif steps:
                self.attention_hidden = True
                self.show("page")
                self.cover(False)
                self.request_page()
        elif self.current_screen == "mascot":
            self.show("page")
            self.request_page()
        else:
            self.on_page_input(steps, push)

    def leave_page(self):
        if self.entered == "sessions":
            self.screens.sessions(self.sessions_page, None)
        elif self.entered == "audio":
            self.screens.audio(False)
        elif self.entered == "timer":
            self.entered = None
            self.screens.timer(self.timer, False, self.timer_done, self.now)
        elif self.entered == "detail":
            self.screens.detail(self.detail_page, False)
        self.entered = None

    def select_row(self, index):
        entries = self.sessions_page["rows"] if self.sessions_page else []
        self.selected = max(0, min(index, len(entries) - 1))
        self.selected_id = entries[self.selected]["id"] if entries else None
        self.screens.sessions(self.sessions_page, self.selected)

    def on_page_input(self, steps, push):
        """Encoder on a visible page: turn pages, or act inside an entered page."""
        now = self.now
        if self.entered is not None:
            self.entered_until = now + MODE_TIMEOUT_S
        if self.entered == "sessions":
            if steps:
                self.select_row(self.selected + steps)
            if push:
                if self.selected_id is not None:
                    self.send({"focus": self.selected_id})
                    print("Encoder: focus", self.selected_id)
                self.leave_page()
        elif self.entered == "detail":
            if steps:
                self.detail_index = max(0, min(self.detail_index + steps, self.detail_page["total"] - 1))
                self.request_page()
            if push:
                self.send({"focus": self.detail_page["id"]})
                print("Encoder: focus", self.detail_page["id"])
                self.leave_page()
        elif self.entered == "timer":
            if steps:
                self.timer.select(steps)
                self.screens.timer(self.timer, True, False, now)
            if push:
                self.timer.start(now)
                self.timer_done = False
                print("Timer: start", self.timer.minutes, "min")
                self.leave_page()
        elif self.entered == "audio":
            if steps:
                self.send({"encoder": steps})
            if push:
                self.leave_page()  # play/pause lives on key 3
        else:
            if steps:
                self.page = (self.page + steps) % len(PAGES)
                self.detail_index = 0  # the detail page starts with the most urgent session
                self.show("page")
                self.request_page()
                print("Encoder: page", PAGES[self.page])
            if push and PAGES[self.page] == "sessions" and self.sessions_page and self.sessions_page["rows"]:
                self.entered = "sessions"
                self.entered_until = now + MODE_TIMEOUT_S
                self.select_row(0)
            elif push and PAGES[self.page] == "detail" and self.detail_page and self.detail_page["total"]:
                self.entered = "detail"
                self.entered_until = now + MODE_TIMEOUT_S
                self.screens.detail(self.detail_page, True)
            elif push and PAGES[self.page] == "timer" and self.timer.running:
                self.timer.stop()
                print("Timer: stop")
                self.screens.timer(self.timer, False, self.timer_done, now)
            elif push and PAGES[self.page] == "timer":
                self.entered = "timer"
                self.entered_until = now + MODE_TIMEOUT_S
                self.timer_done = False
                self.screens.timer(self.timer, True, False, now)
            elif push and PAGES[self.page] == "audio":
                self.entered = "audio"
                self.entered_until = now + MODE_TIMEOUT_S
                self.screens.audio(True)

    def on_button_1(self):
        """Leave an entered page; otherwise go round: pages -> home -> the
        waiting question (if there is one) -> pages. Nothing is acknowledged:
        a new question (see apply_attention) shows up again by itself."""
        if self.entered is not None:
            self.leave_page()
            print("Button 1: leave page")
        else:
            self.manual_override = True
            if self.question_up:
                self.attention_hidden = True
                self.show("page")
                self.cover(False)
                print("Button 1: question -> pages")
            elif self.current_screen == "page":
                self.show("mascot")
                print("Button 1: pages -> home")
            elif self.attention is not None:
                self.attention_hidden = False
                self.cover(True)
                print("Button 1: home -> question")
            else:
                self.show("page")
                print("Button 1: home -> pages")

    # --- Timer ---

    def run_timer(self):
        now = self.now
        if self.timer.finished(now):
            # Time is up: bring the timer page to the front and let it blink.
            print("Timer: done")
            self.timer_done = True
            self.leave_page()
            self.page = PAGES.index("timer")
            self.show("page")
            self.request_page()  # the daemon need not send data for the old page any more
            self.cover(False)
            self.idle_mascot = False
            self.last_input = now
            self.blink_until = now + focus_timer.BLINK_S
        if self.blink_until:
            if now >= self.blink_until:
                self.blink_until = 0
                self.screens.hide_timer(False)
            else:
                self.screens.hide_timer(int(now * 2) % 2 == 1)
        self.screens.timer(self.timer, self.entered == "timer", self.timer_done, now)
        self.screens.timer_indicator(self.timer, now)

    # --- News from the daemon ---

    def on_payload(self, payload):
        now = self.now
        self.latest_payload = payload
        was_disconnected = self.last_serial_update is None
        self.last_serial_update = now
        print("Serial update:", self.latest_payload)
        self.screens.usage(self.latest_payload)
        self.screens.home(self.latest_payload)
        self.apply_pages(payload)
        self.apply_attention(payload.get("attention"))
        if was_disconnected:
            print("Daemon connected")
            self.request_page()
            self.send({"question": self.question_index})

    def apply_pages(self, payload):
        new_sessions = page_data(payload, "sessions")
        if new_sessions is not None:
            self.sessions_page = new_sessions
            if self.entered == "sessions":
                # Keep the selection on the same session while the list reorders.
                ids = [row["id"] for row in self.sessions_page["rows"]]
                if not ids:
                    self.leave_page()
                else:
                    self.select_row(ids.index(self.selected_id) if self.selected_id in ids else self.selected)
            else:
                self.screens.sessions(self.sessions_page, None)
        new_detail = page_data(payload, "detail")
        if new_detail is not None:
            self.detail_page = new_detail
            if self.detail_index >= self.detail_page["total"]:
                self.detail_index = self.detail_page["index"]  # fewer sessions than before
            if self.entered == "detail" and not self.detail_page["total"]:
                self.leave_page()
            self.screens.detail(self.detail_page, self.entered == "detail")
        new_forecast = page_data(payload, "forecast")
        if new_forecast is not None:
            self.screens.forecast(new_forecast, payload["windows"][0])
        if PAGES[self.page] in ("sessions", "detail", "forecast") and page_data(payload, PAGES[self.page]) is None:
            self.request_page()  # daemon (re)started or still on another page

    def apply_attention(self, new_attention):
        now = self.now
        news = attention_is_news(self.attention, new_attention)
        if new_attention is None and self.attention is not None:
            self.attention = None
            self.attention_hidden = False
            self.question_index = 0
            self.cover(False)
            print("No open question")
        elif new_attention is not None:
            if new_attention != self.attention:
                self.screens.attention(new_attention)
            self.attention = new_attention
            if self.question_index >= self.attention["count"]:
                self.question_index = self.attention["index"]  # fewer questions than before
            if news:
                # A new question is news: show it over the wisp, restart the
                # timer, start again with the oldest one.
                self.attention_hidden = False
                self.last_input = now
                self.idle_mascot = False
                self.leave_page()
                self.cover(True)
                if self.question_index:
                    self.question_index = 0
                    self.send({"question": 0})
                print("Question:", self.attention["project"], self.attention["session_id"])

    def on_disconnect(self):
        print("No serial update for {}s -- showing 'disconnected'".format(SERIAL_TIMEOUT_S))
        self.last_serial_update = None
        self.attention = None
        self.question_index = 0
        self.leave_page()
        self.sessions_page = None
        self.detail_page = None
        self.screens.disconnected()
        self.show("page")
        self.cover(False)

    # --- What happens by itself ---

    def check_idle(self):
        now = self.now
        if not self.idle_mascot and now - self.last_input >= IDLE_TIMEOUT_S:
            self.idle_mascot = True
            self.leave_page()
            if self.current_screen != "mascot":
                self.show("mascot")
            self.cover(False)
            print("{}s without input: wisp".format(IDLE_TIMEOUT_S))

    def check_boot(self):
        """End of the boot screen."""
        now = self.now
        if not self.home_on and (self.manual_override or self.idle_mascot or now - self.boot_time >= MASCOT_DURATION):
            if self.current_screen == "mascot" and not self.manual_override and not self.idle_mascot:
                self.show("page")  # end of the boot screen, not the idle wisp
                print("Boot timer: switch to the first page")
            self.home_on = True
            self.screens.boot_over()

    def animate_wisp(self):
        now = self.now
        if self.current_screen == "mascot" and self.home_on:
            # Home: frames and float follow the mood of all sessions.
            counts = self.latest_payload.get("sessions") if self.last_serial_update is not None else None
            spec = boot_screen.MOODS[boot_screen.mood(counts)]
            if now - self.last_frame >= spec["every"]:
                self.frame_step += 1
                frames = spec["frames"]
                self.screens.wisp_frame(frames[self.frame_step % len(frames)])
                self.last_frame = now
            if now - self.last_bob >= spec["bob"]:
                self.bob_index += 1
                offsets = spec["offsets"]
                self.screens.wisp_offset(offsets[self.bob_index % len(offsets)])
                self.last_bob = now
        elif self.current_screen == "mascot":
            if self.blinking_until == 0 and now >= self.next_blink:
                self.screens.wisp_frame("half")
                self.blinking_until = now + boot_screen.BLINK_DURATION
                self.next_blink = now + boot_screen.BLINK_INTERVAL

            if self.blinking_until and now >= self.blinking_until:
                self.screens.wisp_frame("open")
                self.blinking_until = 0

            if now - self.last_bob >= boot_screen.BOB_INTERVAL:
                self.bob_index += 1
                self.screens.wisp_offset(boot_screen.BOB_OFFSETS[self.bob_index % len(boot_screen.BOB_OFFSETS)])
                self.last_bob = now
