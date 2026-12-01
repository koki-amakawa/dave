# Examples

## Launching a Dave Object Model using Fuel URI

To launch a Dave model directly from a Fuel URI, follow these steps:

1. Build and source the workspace:

   ```bash
   colcon build && source install/setup.bash
   ```

2. Launch the model using the specified launch file:

   ```bash
   ros2 launch dave_demos dave_object.launch.py namespace:='mossy_cinder_block' paused:=false
   ```

This method simplifies the process by pulling the model directly from Fuel, ensuring you always have the latest version without needing to manage local files.

## Launching a Dave Sensor Model using Downloaded Model Files

If you prefer to use model files downloaded from Fuel, proceed as follows:

1. Add a hook within the `dave_sensor_models` package to configure the necessary environment variables for Gazebo model lookup.

   ```bash
   cd <path-to-dave_ws>/src/dave/models/dave_sensor_models
   mkdir hooks && cd hooks
   touch dave_sensor_models.dsv.in
   echo "prepend-non-duplicate;GZ_SIM_RESOURCE_PATH;@CMAKE_INSTALL_PREFIX@/share/@PROJECT_NAME@" >> dave_sensor_models.dsv.in
   ```

2. Append the following line to the CMakeLists.txt file in the `dave_sensor_models` package:

   ```bash
   ament_environment_hooks("${CMAKE_CURRENT_SOURCE_DIR}/hooks/${PROJECT_NAME}.dsv.in")
   ```

3. Build and source the workspace:

   ```bash
   cd <path-to-dave_ws>
   colcon build && source install/setup.bash
   ```

4. Launch the model using the provided launch file:

   ```bash
   ros2 launch dave_demos dave_sensor.launch.py namespace:='nortek_dvl500_300' world_name:=dvl_world paused:=false z:=-30
   ```

This approach gives you more control over the models you use, allowing for offline use and customization. It's especially useful when working in environments with limited internet connectivity or when specific model versions are required.

## Launching a Dave Robot Model

Before launching, ensure to build and source the workspace:

```bash
colcon build && source install/setup.bash
```

1. Launching REXROV in dave_ocean_waves.world:

```bash
ros2 launch dave_demos dave_robot.launch.py z:=-5 namespace:=rexrov world_name:=dave_ocean_waves paused:=false
```

2. Launching BlueROV2 in dave_ocean_waves.world:

```bash
ros2 launch dave_demos dave_robot.launch.py z:=-5 namespace:=bluerov2 world_name:=dave_ocean_waves paused:=false
```

3. Launching BlueROV2 Heavy in dave_ocean_waves.world:

```bash
ros2 launch dave_demos dave_robot.launch.py z:=-5 namespace:=bluerov2_heavy world_name:=dave_ocean_waves paused:=false
```

4. Launching Slocum Glider in dave_ocean_waves.world:

```bash
ros2 launch dave_demos dave_robot.launch.py x:=4 z:=-1.5 namespace:=glider_slocum world_name:=dave_ocean_waves paused:=false
```

### Performance (lightweight) options

`dave_robot.launch.py` applies launch-time lightweight transforms by default. Each can be
toggled independently (the source SDF/world files always keep the full-spec values):

| Argument | Default | Effect |
| --- | --- | --- |
| `sonar_lite` | `true` | Multibeam sonar: beams 512→256, vertical rays 300→30, raySkips→1, sonar visualization off. Topics and message layout are unchanged. |
| `use_camera` | `true` | Set to `false` to remove the camera sensor from the robot model entirely. |
| `use_sonar` | `true` | Set to `false` to remove the multibeam sonar sensor from the robot model entirely. |
| `sonar_rate` | (empty) | Override the multibeam sonar update rate in Hz, e.g. `sonar_rate:=1.0`. Empty keeps the model SDF value. |
| `sonar_spec` | `m750d` | Sonar hardware preset. `m750d` matches an Oculus M750d (HF): 1.2 MHz, 20° vertical FOV, 30 m range, bandwidth 9300 Hz (372 range samples at ~80.6 mm as in recorded ping data) and 256 non-equiangular beams from the recorded bearing table. `default` keeps the model SDF values (900 kHz / 12° / 20 m, equiangular). |
| `sonar_beam_visualize` | `false` | Set to `true` to draw the sonar beams in the Gazebo GUI (requires `gui:=true`). For every output beam, two lines mark the lower and upper vertical edges (±`verticalFOV`/2, ±10° in `m750d` mode), so the vertical FOV is visible. Lines start at the sonar and end at the configured `maxDistance` (30 m in `m750d` mode), and follow the vehicle as it moves. |
| `world_lite` | `true` | Disable shadows in the world at launch time. |

With `sonar_spec:=m750d` the `<beams>` value in the model SDF (512, or 256 with
`sonar_lite`) only sets the rendered ray resolution; the 256 output beams are taken
from the bearing table and remapped onto the rendered columns by the sonar plugin.

Example — full-spec sonar with shadows, camera disabled:

```bash
ros2 launch dave_demos dave_robot.launch.py namespace:=uro-demo world_name:=dave_ocean_waves_sonar \
  sonar_lite:=false world_lite:=false use_camera:=false use_teleop:=false paused:=false z:=-3
```

## Launching a World File

To launch a specific world file, you can specify the world name without the `.world` extension. Follow these steps:

1. Build and source the workspace:

```bash
colcon build && source install/setup.bash
```

2. Launch the world using the specified launch file

```bash
ros2 launch dave_demos dave_world.launch.py world_name:='dave_ocean_waves'
```

To check which worlds are available to launch, refer to `models/dave_worlds/worlds` directory.

The world files are linked to use models at https://app.gazebosim.org/ which means you need an internet connection to download the models and it takes some time to download at first launch. The files are saved in temporary directories and are reused in subsequent launches.

In this setup, you can dynamically specify different world files by changing the `world_name` argument in the launch command.
