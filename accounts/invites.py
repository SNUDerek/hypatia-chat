"""Short, readable one-time codes for invitation-only signups."""

import secrets

ADJECTIVES = """
Able Agile Airy Amber Ancient Arctic Ardent Ashen Astral Autumn Azure Balanced
Bashful Beaming Beautiful Big Bitter Black Blissful Blue Bold Bouncy Brave Breezy
Bright Brilliant Brisk Bronze Brown Bubbly Busy Calm Candid Careful Caring Casual
Cautious Charming Cheerful Cherry Chilly Clever Cloudy Cozy Cold Colorful Cool
Copper Coral Cosmic Crafty Creamy Crimson Crisp Crystal Curious Cuddly Dainty Daring
Dark Dawn Deep Delicate Dewy Diligent Dim Distant Dreamy Dry Dusty Eager Early
Earthy Easy Elegant Emerald Empty Endless Energetic Fair Faithful Fancy Far Fast
Fearless Fierce Fiery Fine Flat Fluffy Flying Foggy Forest Free Fresh Friendly
Frosty Frozen Funny Fuzzy Gentle Giant Glad Gleaming Glittery Glowing Golden Good
Graceful Grand Gray Great Green Happy Hazy Hidden High Honest Honey Hopeful Hot
Humble Hungry Icy Indigo Ivory Jade Jolly Joyful Keen Kind Large Late Lavender
Lazy Leafy Lemon Light Lilac Lime Little Lively Lonely Long Loud Lovely Lucky Lunar
Lush Magic Magnetic Merry Mighty Mild Mint Misty Modern Mossy Mysterious Narrow
Neat Nice Nimble Noble Ocean Odd Olive Open Orange Pale Patient Peach Peaceful
Pearl Pink Plain Playful Pleasant Plush Polar Polite Proud Purple Quick Quiet
Radiant Rainy Rapid Rare Ready Red Regal Rich Rising Rocky Rosy Round Royal Ruby
Rusty Sandy Scarlet Secret Shady Sharp Shiny Short Shy Silent Silky Silver Simple
Sleepy Slow Small Smart Smooth Snowy Soft Solar Solid Sparkly Speedy Spicy Spring
Steady Still Stormy Strong Summer Sunny Sweet Swift Tall Teal Tender Thoughtful
Tiny Tough True Velvet Violet Warm Wavy White Wide Wild Windy Winter Wise Witty
Yellow Young Zesty Alert Amused Auburn Blushing Coolheaded Dancing Dusk Electric
Excited Floral Glacial Goldenrod Happygoing Helpful Hidden Honest Juicy Lazy
Lemonade Loyal Maroon Midnight Musical Muted Navy New Noble Oceanic Peachy Plum
Rainbow Relaxed Sapphire Singing Smiling Starry Steel Sturdy Tangerine Tidy Turquoise
""".split()
NOUNS = """
Acorn Albatross Alpaca Anchor Ant Antelope Apple Apricot Armadillo Arrow Aspen
Astronaut Atlas Avalanche Axe Badger Balloon Bamboo Banana Barn Basil Basket
Bear Beaver Bee Beetle Bell Berry Bike Birch Bird Blanket Boat Book Bottle
Boulder Bowl Box Bridge Brook Bucket Buffalo Butterfly Button Cabin Cactus
Cake Camel Camera Candle Canoe Canyon Cap Castle Cat Cedar Chair Chameleon
Cheetah Cherry Chestnut Chick Chicken Chipmunk Circle Clock Cloud Clover Coat
Cobra Coconut Comet Compass Computer Condor Cookie Coral Cougar Crane Cricket
Crown Cup Daisy Deer Desert Diamond Dinosaur Dog Dolphin Donkey Dove Dragon
Dragonfly Drum Duck Eagle Earth Elephant Elm Falcon Feather Fern Firefly Fish
Flamingo Flower Flute Forest Fox Frog Galaxy Garden Gazelle Gecko Giraffe Goat
Goose Grape Grass Guitar Hammer Harbor Hare Hawk Heart Hedgehog Heron Hill
Hippo Horse House Hummingbird Iceberg Island Jaguar Jellyfish Kangaroo Key
Kite Kitten Kiwi Koala Lake Lamp Lantern Leaf Lemon Leopard Lighthouse Lion
Lizard Llama Lobster Lotus Lynx Mango Maple Marble Meadow Meteor Mirror Mole
Monkey Moon Moose Mountain Mouse Mushroom Nectar Nest Oak Ocean Octopus Orange
Otter Owl Panda Panther Parrot Peach Peacock Pear Pebble Penguin Pepper Piano
Pine Planet Plum Pond Pony Puppy Rabbit Raccoon Rain Rainbow Raven Reef Rhino
River Road Robin Rock Rocket Rose Sail Salmon Sand Seal Shark Shell Ship Shoe
Shrimp Sky Sloth Snail Snowflake Sparrow Spider Spoon Spring Squirrel Star
Stone Storm Sun Swan Table Tiger Tower Train Tree Tulip Turtle Unicorn Valley
Violin Volcano Waterfall Wave Whale Willow Wind Wolf Woodpecker Zebra Bellflower
Blossom Bonsai Breeze Bubble Cabin Camellia Carpet Carrot Carriage Chest Cloudberry
Coyote Crab Crocodile Crystal Dandelion Dawn Dragonfruit Dune Echo Egg Emerald
Fawn Finch Fir Forest Fountain Gate Glacier Goldfish Gorilla Harbor Hat Honey
Ice Jasmine Jay Jelly Jewel Juniper Kingfisher Lagoon Lighthouse Lily Lobster
Macaw Magnet Marmot Melon Mint Mountain Nectarine Orchid Paddle Palm Papaya
Pencil Pigeon Puffin Quartz Robin Sapphire Scooter Sprout Sunflower Walnut
""".split()
ADJECTIVES = list(dict.fromkeys(ADJECTIVES))
NOUNS = list(dict.fromkeys(NOUNS))


def generate():
    first, second = secrets.SystemRandom().sample(ADJECTIVES, 2)
    return first + second + secrets.choice(NOUNS)
