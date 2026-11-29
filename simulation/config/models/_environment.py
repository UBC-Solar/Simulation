from simulation.config.models import Config, ConfigDict, CompetitionConfig, WeatherQuery


class EnvironmentConfig(Config):
    """
    Configuration object which describes the environment of a simulation (weather, route, competition).

    Weather is given as how to query a forecast, since the weather itself can't be chosen like a route.
    """

    model_config = ConfigDict(frozen=True)

    competition_config: (
        CompetitionConfig  # The competition that data is being requisitioned for
    )

    weather_query_config: WeatherQuery
