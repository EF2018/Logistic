#!/usr/bin/env python3

import sys
from datetime import datetime
import os
import openrouteservice
import json
from itertools import permutations
from itertools import combinations
import argparse
import heapq
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("logistic.log", encoding="utf-8"),
        logging.StreamHandler()  # ← вывод в консоль
    ]

)
key = "eyJvcmciOiI1YjNjZTM1OTc4NTExMTAwMDFjZjYyNDgiLCJpZCI6IjAzMjIyNzQ0ZDBjMTQ3YTliNWYyZGM3MzFjNTc2ZTEwIiwiaCI6Im11cm11cjY0In0="
client = openrouteservice.Client(key=key)
order_file_name = "Routes_example_file.json"


class RouteCollection:
    def __init__(self, orders_in, cost):
        self._orders_in = orders_in
        self._distance_dict = self.init_distance_dictionary()
        self._routes = self.get_routes(cost)

    @property
    def Routes(self):
        return self._routes

    def init_distance_dictionary(self):
        logging.info("Initiate distance dictionary...")
        distance_dict = dict()
        if os.path.exists("distances.json"):
            with open("distances.json", "r") as file:
                distance_dict = json.load(file)
                logging.info("Distance dictionary was loaded")

        points = get_all_points_by_order(self._orders_in)
        routes_permutations = list(permutations(points, 2))
        for r in routes_permutations:
            key_dist = "{}; {}".format(r[0]["coords"], r[1]["coords"])
            if key_dist not in distance_dict:
                dist = route_distance(r)
                distance_dict[key_dist] = dist

        with open("distances.json", "w") as file:
            json.dump(distance_dict, file)
        #            logging.info("New distance dictionary was saved")

        return distance_dict

    def route_distance(self, route_in):
        distance = 0
        for i in range(len(route_in) - 1):
            coord1 = route_in[i]["coords"]
            coord2 = route_in[i + 1]["coords"]
            new_route = client.directions(
                coordinates=[coord1, coord2],
                profile='driving-car',
                format='geojson'
            )
            distance = distance + new_route['features'][0]['properties']['segments'][0]['distance'] / 1000  # в км
            # distance += geodesic(coord1, coord2).km
        return distance

    def get_routes(self, cost):
        logging.info("Generating routes combinations...")
        all_combos = []
        for c in range(1, len(self._orders_in) + 1):
            for combo in combinations(self._orders_in, c):
                all_combos.append(combo)

        all_routes = list()
        for combo in all_combos:
            # тут проверить все комбинации и переборы
            points_o = get_all_points_by_order(combo)
            permutation_list = list(permutations(points_o))
            for points in permutation_list:
                route = Route(points, combo)
                if route.is_valid:
                    for i in range(len(points) - 1):
                        key_dist = "{}; {}".format(points[i]["coords"], points[i + 1]["coords"])
                        route.distance = route.distance + self._distance_dict[key_dist]
                    if ((route.rate / route.distance - cost) * route.distance) > 0:
                        all_routes.append(route)

        logging.info("Generated {} routes".format(len(all_routes)))
        return all_routes


def get_all_points_by_order(orders):
    points = list()
    for order in orders:
        points.append({
            "order_id": order["order_id"],
            "city": order["load-city"],
            "coords": order["load-coords"],
            "action": "load"
        })
        points.append({
            "order_id": order["order_id"],
            "city": order["unload-city"],
            "coords": order["unload-coords"],
            "action": "unload"
        })
    return points


class Route:
    def __init__(self, places_by_order, orders_in):
        self._orders = orders_in
        self._places_by_order = places_by_order
        self._rate = self.get_rate()
        self._is_valid = self.get_valid()
        self._distance = 0  # route_distance(places_by_order)

    @property
    def is_valid(self):
        return self._is_valid

    @property
    def rate(self):
        return self._rate

    @property
    def distance(self):
        return self._distance

    @distance.setter
    def distance(self, value):
        if value < 0:
            raise ValueError("присваиваемое занчение не может быть меньше 0")
        self._distance = value

    @property
    def rate(self):
        return self._rate

    @property
    def places_by_order(self):
        return self._places_by_order

    def get_rate(self):
        return sum(order.get("rate", 0) for order in self._orders)

    def get_valid(self):
        return is_valid_route(self.places_by_order)

    def print(self, cost, idx=""):
        cities = " > ".join([f"{p['city']}({p['action']})" for p in self.places_by_order])
        profitability = self.rate / self.distance
        net_profit = (profitability - cost) * self.distance
        print(f"Route {idx}:  {cities} | distance: {self.distance:.2f} km | {profitability:.2f} per km | "
              f"net profit {net_profit:.2f}")


def parse_order_file():
    logging.info("Reading orders...")
    file_path = os.path.join(os.getcwd(), order_file_name)
    # we have to get list of orders in class format as output
    with open(file_path, "r") as f:
        content = f.read()
    return json.loads(content)


def is_valid_route(route):
    order_positions = {}  # для каждого order_id храним позиции load и unload
    for idx, point in enumerate(route):
        oid = point["order_id"]
        action = point["action"]
        if oid not in order_positions:
            order_positions[oid] = {"load": [], "unload": []}
        order_positions[oid][action].append(idx)

    # Проверяем, что для каждого order_id load идет до unload
    for positions in order_positions.values():
        if positions["load"] and positions["unload"]:
            if min(positions["unload"]) < max(positions["load"]):
                return False
    return True


def route_distance(route_in):
    distance = 0
    for i in range(len(route_in) - 1):
        coord1 = route_in[i]["coords"]
        coord2 = route_in[i + 1]["coords"]
        new_route = client.directions(
            coordinates=[coord1, coord2],
            profile='driving-car',
            format='geojson'
        )
        distance = distance + new_route['features'][0]['properties']['segments'][0]['distance'] / 1000  # в км
        # distance += geodesic(coord1, coord2).km
    return distance


def save_data(content, file_name):
    logging.info("Saving orders...")
    with open(file_name, "w") as file:
        json.dump(content, file)


def cmd_add_new_order(args):
    logging.info("Adding new order...")
    orders = parse_order_file()
    new_order = {}
    new_order["load-city"] = args.load_city
    new_order["load-coords"] = args.load_coord
    new_order["unload-city"] = args.unload_city
    new_order["unload-coords"] = args.unload_coord
    new_order["rate"] = args.rate
    new_order["order_id"] = (max(orders, key=lambda x: x["order_id"]))["order_id"] + 1
    orders.append(new_order)
    save_data(orders, order_file_name)
    logging.info("Order was added succesfully")


def cmd_delete_order(args):
    orders = parse_order_file()
    orders_without_deleted_order = [o for o in orders if o["order_id"] != args.id]
    if len(orders) == len(orders_without_deleted_order):
        logging.info("Order with id {} not found".format(args.id))
    else:
        save_data(orders_without_deleted_order, order_file_name)
        logging.info("Order with id {} was succesfully deleted".format(args.id))


def cmd_list_orders(args):
    logging.info("List orders...")
    orders = parse_order_file()
    for order in orders:
        print(f"Id: {order['order_id']} {order['load-city']} {order['load-coords']} - "
              f"{order['unload-city']}{order['unload-coords']}: "
              f"{order['rate']}")


def cmd_find(args):
    logging.info("Finding launched...")
    orders = parse_order_file()
    logging.info("Read {} orders".format(len(orders)))
    col = RouteCollection(orders, args.cost)
    logging.info("Find out {} most profitable routes".format(len(col.Routes)))
    best_routes = heapq.nlargest(args.count, col.Routes, key=lambda x: ((x.rate / x.distance - args.cost) * x.distance))

    for idx, route in enumerate(best_routes, 1):
        route.print(args.cost, idx)


def main():
    #breakpoint()
    parser = argparse.ArgumentParser(prog="Logistic", description="Intended for build and manage transport orders")
    subparsers = parser.add_subparsers(dest="command", required=True)

    add_order = subparsers.add_parser("add-order", help="add new order")
    add_order.add_argument("--load-city", type=str, help="load city")
    add_order.add_argument("--load-coord", type=str, help="load coordinate city")
    add_order.add_argument("--unload-city", type=str, help="unload city")
    add_order.add_argument("--unload-coord", type=str, help="unload coordinate city")
    add_order.add_argument("--rate", type=int, default=1)
    add_order.set_defaults(func=cmd_add_new_order)

    delete_order = subparsers.add_parser("delete-order", help="add new order")
    delete_order.add_argument("--id", type=str, help="order id")
    delete_order.set_defaults(func=cmd_delete_order)

    list_orders = subparsers.add_parser("list-order", help="show all orders")
    list_orders.set_defaults(func=cmd_list_orders)

    find = subparsers.add_parser("find", help="start search routes")
    find.add_argument("--count", type=int, default=100)
    find.add_argument("--cost", type=int, default=0)
    find.set_defaults(func=cmd_find)

    list_autos = subparsers.add_parser("list-auto", help="show all autos")

    # if args.command == "add-order":
    #     add_order(args.load, args.upload, args.rate)
    # if args.command == "add-auto":
    #     add_auto(args.location)
    # if args.command == "find":
    # if args.command == "list-order":
    #     list_orders()
    # if args.command == "list-auto":
    #     list_autos()

    args = parser.parse_args()
    logging.info("Command: %s", args.command)
    logging.info("Arguments: %s", vars(args))

    if not hasattr(args, "func"):
        parser.print_help()
        return

    args.func(args)

    # cmd_delete_order(104)


if __name__ == '__main__':
    main()
#    sys.exit(main())
