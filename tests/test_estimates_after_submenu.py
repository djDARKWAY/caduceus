from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import Menu, MenuItem
from caduceus.controllers.navigation import Navigation, finish_estimates, press


def test_coming_back_from_a_submenu_keeps_the_estimates_of_the_menu() -> None:
    submenu = Menu("sub", (MenuItem("inside"),))
    cleanups = Menu(
        "cleanups",
        (MenuItem("list", submenu_loader=lambda: submenu), MenuItem("cache", estimate=lambda: 5)),
    )
    navigation = finish_estimates(Navigation(menus=(cleanups,)), {"cache": 5})

    back = press(press(navigation, Key.ENTER), Key.BACK)

    assert back.estimates == {"cache": 5}
