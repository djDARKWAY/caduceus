from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import Menu, MenuItem
from caduceus.controllers.navigation import Navigation, finish_estimates, press


def test_submenu_return_keeps_estimates() -> None:
    submenu = Menu("sub", (MenuItem("inside"),))
    cleanups = Menu(
        "cleanups",
        (MenuItem("list", submenu_loader=lambda: submenu), MenuItem("cache", estimate=lambda: 5)),
    )
    navigation = finish_estimates(Navigation(menus=(cleanups,)), {"cache": 5})

    back = press(press(navigation, Key.ENTER), Key.BACK)

    assert back.estimates == {"cache": 5}
